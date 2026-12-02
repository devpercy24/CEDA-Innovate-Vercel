"""Public intake workflow and applicant/reviewer Idea 360 view.

Never expose a draft to reviewers or accept step N before steps < N have been saved.
"""
import json
import secrets
import io
import uuid
import zipfile
from pathlib import Path
from starlette.datastructures import UploadFile
from fastapi import Request, Depends, Form, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession
from .models import (Idea, IdeaJourney, Idea360Profile, Idea360Answer, Idea360Snapshot,
                     Idea360Note, Idea360Research, StatusEvent, IdeaClassification, User, Content, PortalAsset, Attachment, Assignment, now)
from .journey import (STEPS, FIELDS, CHOICES, SECTORS, visible_fields,
                      validate_step, validate_complete, summarize, choice_label)
from .security import audit
from .services import notify
from .idea360_adviser import advice_for
from .storage import save_file, MAX_DOCUMENT_BYTES, MAX_DOCUMENT_LABEL


def install(app, need_user, csrf, db_dep, render, go, can_access_idea, broadcast, rate):
    def draft_for(db,request,idea_id):
        user=need_user(request,db,('submitter',))
        idea=db.get(Idea,idea_id)
        journey=db.get(IdeaJourney,idea_id)
        if not idea or idea.owner_id!=user.id or idea.status!='draft' or not journey:
            raise HTTPException(404,'Draft not found')
        return user,idea,journey

    def answers_for(db,idea_id):
        return {a.question_key:a.answer for a in db.scalars(select(Idea360Answer).where(Idea360Answer.idea_id==idea_id))}
    def application_fields(db, active_only=True):
        query = select(Content).where(Content.kind == 'application_field')
        if active_only:
            query = query.where(Content.published.is_(True))
        rows = list(db.scalars(query.order_by(Content.id)))
        return [{'id': item.id, 'label': item.title,
                 'hint': json.loads(item.body).get('hint', ''),
                 'required': bool(json.loads(item.body).get('required', False))}
                for item in rows]


    @app.get('/intake/new')
    def intro(request:Request, db:DbSession=Depends(db_dep)):
        user=need_user(request,db,('submitter',))
        drafts=list(db.scalars(select(Idea).where(Idea.owner_id==user.id,Idea.status=='draft').order_by(Idea.id.desc())))
        content=list(db.scalars(select(Content).where(Content.kind=='application', Content.published.is_(True)).order_by(Content.id.desc())))
        documents=list(db.scalars(select(PortalAsset).order_by(PortalAsset.id.desc())))
        return render(request,'journey_intro.html',user=user,drafts=drafts,application_content=content,documents=documents)

    @app.post('/ideas/new')
    def start(request:Request, db:DbSession=Depends(db_dep)):
        csrf(request)
        user=need_user(request,db,('submitter',))
        rate(db,'journey-start:'+str(user.id),15,60)
        idea=Idea(reference='CEDA-'+str(now().year)+'-'+secrets.token_hex(4).upper(),
                  owner_id=user.id,title='New innovation idea',summary='',problem='',solution='',impact='',status='draft')
        db.add(idea); db.flush()
        db.add(IdeaJourney(idea_id=idea.id,current_step=1))
        db.add(Idea360Profile(idea_id=idea.id,sector='other'))
        db.add(IdeaClassification(idea_id=idea.id,innovation_area='other'))
        audit(db,user,'journey.start','idea',idea.id);db.commit()
        return go(f'/journey/{idea.id}/1')

    @app.get('/journey/{idea_id}/{step}')
    def step_page(request:Request, idea_id:int, step:int, db:DbSession=Depends(db_dep)):
        user,idea,journey=draft_for(db,request,idea_id)
        if not 1<=step<=5:raise HTTPException(404)
        if step>journey.current_step:return go(f'/journey/{idea_id}/{journey.current_step}')
        answers=answers_for(db,idea_id)
        sector=answers.get('sector','other')
        return render(request,'journey_step.html',user=user,idea=idea,journey=journey,
            steps=STEPS,step=step,meta=STEPS[step-1],answers=answers,
            fields=visible_fields(step,sector),choices=CHOICES,sectors=SECTORS,
            choice_label=choice_label,adviser=advice_for(answers) if answers else None,
            application_fields=application_fields(db) if step==5 else [],
            attachments=list(db.scalars(select(Attachment).where(Attachment.idea_id==idea_id))) if step==5 else [],
            report=summarize(answers) if step==5 and all(k in answers for k in FIELDS[4]) else None)

    @app.post('/journey/{idea_id}/{step}')
    async def save_step(request:Request,idea_id:int,step:int,db:DbSession=Depends(db_dep)):
        csrf(request)
        user,idea,journey=draft_for(db,request,idea_id)
        if not 1<=step<=5:raise HTTPException(404)
        if step>journey.current_step:raise HTTPException(409,'Finish the previous stage first')
        form=await request.form()
        answers=answers_for(db,idea_id)
        sector=(form.get('sector') if step==1 else answers.get('sector','other'))
        data={key:form.get(key,'') for key in visible_fields(step,sector)}
        cleaned=validate_step(step,data,sector)
        if step==5:
            for question in application_fields(db):
                key = 'extra_' + str(question['id'])
                value = form.get(key, '')
                if not isinstance(value, str):
                    raise HTTPException(422, 'Invalid application answer')
                value = value.strip()
                if question['required'] and len(value) < 5:
                    raise HTTPException(422, 'Please complete ' + question['label'])
                if len(value) > 1000:
                    raise HTTPException(422, 'Additional application answers must be 1000 characters or fewer')
                cleaned[key] = value
                # Snapshot label so future admin edits cannot silently change past review evidence.
                cleaned['extra_label_' + str(question['id'])] = question['label']
        supporting_document = None
        if step==5:
            if journey.current_step!=5:raise HTTPException(409,'Complete the earlier stages')
            if form.get('agree')!='yes':raise HTTPException(422,'Please confirm your information before submitting')
            answers.update(cleaned);validate_complete(answers)
            uploaded = form.get('supporting_document')
            if isinstance(uploaded, UploadFile) and uploaded.filename:
                ext = Path(uploaded.filename).suffix.lower()
                allowed = {
                    '.pdf':'application/pdf', '.png':'image/png',
                    '.jpg':'image/jpeg', '.jpeg':'image/jpeg',
                    '.docx':'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
                }
                if ext not in allowed:
                    raise HTTPException(415, 'Supporting documents must be PDF, DOCX, PNG or JPG')
                contents = await uploaded.read(MAX_DOCUMENT_BYTES+1)
                if len(contents)>MAX_DOCUMENT_BYTES:
                    raise HTTPException(413, f'Maximum supporting document size is {MAX_DOCUMENT_LABEL}')
                if ext == '.docx':
                    try:
                        with zipfile.ZipFile(io.BytesIO(contents)) as archive:
                            names = {item.filename for item in archive.infolist()}
                            if not {'[Content_Types].xml','word/document.xml'}.issubset(names):
                                raise ValueError('Invalid Word file')
                            if sum(item.file_size for item in archive.infolist()) > 30*1024*1024:
                                raise ValueError('Word file expanded too far')
                    except (zipfile.BadZipFile,ValueError,OverflowError):
                        raise HTTPException(415,'Invalid Word file')
                elif not (contents.startswith(b'%PDF-') if ext=='.pdf' else
                          contents.startswith(b'\x89PNG\r\n\x1a\n') if ext=='.png' else
                          contents.startswith(b'\xff\xd8\xff')):
                    raise HTTPException(415,'Supporting file does not match extension')
                supporting_document=(uuid.uuid4().hex+ext, contents, allowed[ext], Path(uploaded.filename).name[:255])
        for key,value in cleaned.items():
            existing=db.scalar(select(Idea360Answer).where(Idea360Answer.idea_id==idea_id,Idea360Answer.question_key==key))
            if existing:existing.answer=value
            else:db.add(Idea360Answer(idea_id=idea_id,question_key=key,answer=value))
        if step==1:
            old_sector=db.get(Idea360Profile,idea_id).sector
            db.get(Idea360Profile,idea_id).sector=cleaned['sector']
            idea.title=cleaned['title'];idea.problem=cleaned['problem'];idea.solution=cleaned['solution']
            db.get(IdeaClassification,idea_id).innovation_area=cleaned['sector']
            if step<journey.current_step and old_sector!=cleaned['sector']:
                for key in ('water_source','land_access'):
                    rec=db.scalar(select(Idea360Answer).where(Idea360Answer.idea_id==idea_id,Idea360Answer.question_key==key))
                    if rec:db.delete(rec)
                journey.current_step=2
        if step<5:
            journey.current_step=max(journey.current_step,step+1)
            audit(db,user,f'journey.step{step}','idea',idea_id)
            next_step=step+1 if step>=journey.current_step-1 else journey.current_step
            db.commit();return go(f'/journey/{idea_id}/{next_step}')
        idea.summary=idea.solution[:2500]
        idea.impact=cleaned['impact']
        idea.status='submitted'
        journey.completed_at=now()
        if supporting_document:
            key, contents, mime, filename = supporting_document
            save_file(db, key, contents)
            db.add(Attachment(idea_id=idea.id, uploader_id=user.id, filename=filename,
                              storage_key=key, content_type=mime, byte_size=len(contents)))
            audit(db,user,'attachment.upload_with_submission','idea',idea.id)
        report=summarize(answers)
        report['adviser']=advice_for(answers)
        db.add(Idea360Snapshot(idea_id=idea.id,author_id=user.id,revision=1,
                               idea_version=idea.version,engine='evidence_rules',
                               report_json=json.dumps(report)))
        db.add(StatusEvent(idea_id=idea.id,actor_id=user.id,from_status='draft',to_status='submitted',note='Idea 360 completed'))
        audit(db,user,'idea.submit','idea',idea.id)
        notify(db,user.id,'Your idea was submitted. Follow its progress in your dashboard.',f'/ideas/{idea.id}')
        broadcast(db,'admin',f'New idea {idea.reference} requires evaluator assignment.',f'/ideas/{idea.id}')
        db.commit()
        return go(f'/ideas/{idea.id}?submitted=1')

    @app.get('/ideas/{idea_id}/assessment')
    def assessment(request:Request,idea_id:int,db:DbSession=Depends(db_dep)):
        user=need_user(request,db,('submitter','evaluator','adjudicator','admin'))
        idea=db.get(Idea,idea_id)
        if not idea or idea.status=='draft' or not can_access_idea(db,user,idea):
            raise HTTPException(404,'Assessment not found')
        answers=answers_for(db,idea_id)
        snapshot=db.scalar(select(Idea360Snapshot).where(Idea360Snapshot.idea_id==idea_id).order_by(Idea360Snapshot.id.desc()))
        report=json.loads(snapshot.report_json) if snapshot else None
        if report and 'adviser' not in report:report['adviser']=advice_for(answers)
        notes=list(db.scalars(select(Idea360Note).where(Idea360Note.idea_id==idea_id).order_by(Idea360Note.id.desc())))
        if user.role=='submitter':notes=[x for x in notes if x.visibility=='applicant']
        authors={u.id:f'{u.first_name} {u.last_name}' for u in db.scalars(select(User).where(User.id.in_([x.author_id for x in notes] or [-1])))}
        latest_research=db.scalar(select(Idea360Research).where(Idea360Research.idea_id==idea_id,Idea360Research.idea_version==idea.version).order_by(Idea360Research.id.desc()))
        custom_answers=[{'label': answers.get('extra_label_'+str(q['id']),q['label']),
                         'value': answers.get('extra_'+str(q['id']), '')}
                        for q in application_fields(db, active_only=False)
                        if answers.get('extra_'+str(q['id']), '')]
        return render(request,'assessment.html',user=user,idea=idea,answers=answers,report=report,
                      research=latest_research,ai_enabled=bool(__import__('os').getenv('IDEA360_AI_ENDPOINT','') or (__import__('os').getenv('IDEA360_AI_PROVIDER','')=='openai' and __import__('os').getenv('OPENAI_API_KEY',''))), 
                      steps=STEPS,fields=FIELDS,choice_label=choice_label,notes=notes,authors=authors,
                      custom_answers=custom_answers,
                      evaluation_assigned=bool(db.scalar(select(Assignment.id).where(Assignment.idea_id==idea_id,Assignment.evaluator_id==user.id))) if user.role=='evaluator' else False)

    @app.post('/ideas/{idea_id}/assessment/notes')
    def add_note(request:Request,idea_id:int,step:int=Form(...),visibility:str=Form(...),message:str=Form(...),db:DbSession=Depends(db_dep)):
        csrf(request)
        user=need_user(request,db,('admin','evaluator','adjudicator'))
        idea=db.get(Idea,idea_id)
        if not idea or idea.status=='draft' or not can_access_idea(db,user,idea):raise HTTPException(404)
        if user.role=='evaluator' and not db.scalar(select(Assignment.id).where(Assignment.idea_id==idea_id,Assignment.evaluator_id==user.id)):
            raise HTTPException(403,'Evaluation guidance requires assignment')
        if step not in range(1,6) or visibility not in ('applicant','internal') or not 10<=len(message.strip())<=3000:
            raise HTTPException(422,'Please enter valid guidance')
        db.add(Idea360Note(idea_id=idea_id,author_id=user.id,level=step,visibility=visibility,message=message.strip()))
        if visibility=='applicant':notify(db,idea.owner_id,'You received feedback on your Idea 360 assessment.',f'/ideas/{idea_id}/assessment')
        audit(db,user,'assessment.comment','idea',idea_id);db.commit()
        return go(f'/ideas/{idea_id}/assessment#feedback')
