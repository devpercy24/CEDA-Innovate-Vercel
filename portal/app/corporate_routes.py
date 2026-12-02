"""Additive corporate workflows mounted onto the existing FastAPI application."""
import io
import os
import re
import secrets
from pathlib import Path
from fastapi import Request, Depends, Form, File, UploadFile, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select, delete, func
from sqlalchemy.orm import Session as DbSession
from PIL import Image, UnidentifiedImageError
from .models import User, Idea, Criterion, Assignment, Score, EvaluationReview, Session, Preference, Idea360Answer, Idea360Profile, Idea360Research, now
from .security import (audit, create_token, consume_token, validate_password,
                       hash_password, digest_token)
from .services import move_idea, notify, send_email
from .model_adviser import request_model_advice
from .production import base_url
from .storage import save_file, serve_file, delete_file

Image.MAX_IMAGE_PIXELS=12_000_000

def install(app, need_user, csrf, db_dep, render, go, all_reviews_complete, broadcast, rate, client_addr):

    @app.get('/account/profile')
    def account_profile(request:Request,db:DbSession=Depends(db_dep)):
        user=need_user(request,db)
        return render(request,'profile.html',user=user)

    @app.post('/account/profile')
    def update_profile(request:Request,first_name:str=Form(...),last_name:str=Form(...),
                       phone:str=Form(''),address:str=Form(''),db:DbSession=Depends(db_dep)):
        csrf(request)
        user=need_user(request,db)
        first_name,last_name,phone,address=(v.strip() for v in (first_name,last_name,phone,address))
        if not (2<=len(first_name)<=100 and 2<=len(last_name)<=100):
            raise HTTPException(422,'Enter your first name and surname (2–100 characters).')
        if any(ord(ch)<32 for ch in first_name+last_name+address):
            raise HTTPException(422,'Please remove control characters from the profile.')
        if len(address)>255 or not re.fullmatch(r'[+0-9()\s-]{0,32}',phone):
            raise HTTPException(422,'Check the address or telephone number.')
        user.first_name=first_name;user.last_name=last_name
        user.phone=phone;user.address=address
        audit(db,user,'account.profile_update','user',user.id)
        db.commit()
        return go('/account/profile?updated=1')

    @app.post('/account/avatar')
    async def update_avatar(request:Request,file:UploadFile=File(...),db:DbSession=Depends(db_dep)):
        csrf(request);user=need_user(request,db)
        if file.content_type not in ('image/jpeg','image/png','image/webp'):
            raise HTTPException(422,'Choose a JPG, PNG or WEBP photograph.')
        blob=await file.read(2_000_001)
        if len(blob)>2_000_000:
            raise HTTPException(413,'Profile photos must be smaller than 2 MB.')
        if len(blob)<20:
            raise HTTPException(422,'The selected photograph is invalid.')
        try:
            with Image.open(io.BytesIO(blob)) as image:
                image.verify()
            with Image.open(io.BytesIO(blob)) as image:
                if image.width*image.height>12_000_000:raise ValueError('Image too large')
                rgb=image.convert('RGB');rgb.thumbnail((320,320))
                output=io.BytesIO();rgb.save(output,format='JPEG',quality=86,optimize=True)
        except (UnidentifiedImageError,OSError,ValueError,Image.DecompressionBombError):
            raise HTTPException(422,'The selected photograph is invalid or cannot be processed.')
        key=secrets.token_hex(20)+'.jpg'
        save_file(db, key, output.getvalue(), avatar=True)
        old=user.avatar_key
        user.avatar_key=key
        audit(db,user,'account.avatar_update','user',user.id)
        if old:delete_file(db, old, avatar=True)
        db.commit()
        return go('/account/profile?updated=1')

    @app.get('/account/avatar')
    def avatar(request:Request,db:DbSession=Depends(db_dep)):
        user=need_user(request,db)
        if not user.avatar_key:raise HTTPException(404)
        return serve_file(db, user.avatar_key, avatar=True)

    @app.post('/ideas/{idea_id}/assign-team')
    def assign_evaluation_team(request:Request,idea_id:int,evaluator_ids:list[int]=Form(...),
                               db:DbSession=Depends(db_dep)):
        csrf(request);actor=need_user(request,db,('admin',))
        idea=db.scalar(select(Idea).where(Idea.id==idea_id).with_for_update())
        if not idea or idea.status not in ('submitted','resubmitted','under_review'):
            raise HTTPException(409,'Evaluation assignments are closed at this stage.')
        ids=list(dict.fromkeys(evaluator_ids))
        if not ids or len(ids)>20:
            raise HTTPException(422,'Select between 1 and 20 evaluators.')
        evaluators=list(db.scalars(select(User).where(User.id.in_(ids))))
        if len(evaluators)!=len(ids) or any(e.role!='evaluator' or not e.is_active or not e.verified for e in evaluators):
            raise HTTPException(422,'Select only verified active evaluators.')
        existing=set(db.scalars(select(Assignment.evaluator_id).where(Assignment.idea_id==idea_id)))
        newly_assigned=[id for id in ids if id not in existing]
        if not newly_assigned:
            raise HTTPException(409,'All selected evaluators are already assigned.')
        for evaluator_id in newly_assigned:
            db.add(Assignment(idea_id=idea_id,evaluator_id=evaluator_id))
            notify(db,evaluator_id,f'You have been assigned idea {idea.reference}.',f'/ideas/{idea_id}')
        if idea.status in ('submitted','resubmitted'):
            move_idea(db,idea,actor,'under_review','Evaluation team assigned')
        audit(db,actor,'evaluation.team_assign','idea',idea_id,','.join(map(str,newly_assigned)))
        db.commit()
        return go(f'/ideas/{idea_id}')

    @app.post('/admin/applicants/invite')
    def invite_applicant(request:Request,first_name:str=Form(...),last_name:str=Form(...),
                         email:str=Form(...),db:DbSession=Depends(db_dep)):
        csrf(request);actor=need_user(request,db,('admin',))
        rate(db,'admin-invite:'+str(actor.id),25,60)
        email=email.lower().strip()
        first_name=first_name.strip();last_name=last_name.strip()
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or len(email)>254:
            raise HTTPException(422,'Enter a valid email address.')
        if not (2<=len(first_name)<=100 and 2<=len(last_name)<=100):
            raise HTTPException(422,'Enter the applicant’s name.')
        if db.scalar(select(User.id).where(User.email==email)):
            raise HTTPException(409,'An account already exists for this email address.')
        # The random provisional secret is never shown; the applicant sets a password
        # using a single-use activation link and proves possession of the mailbox.
        provisional='CeDa!'+secrets.token_urlsafe(28)+'7'
        user=User(first_name=first_name,last_name=last_name,email=email,
                  password_hash=hash_password(provisional),role='submitter',verified=False)
        db.add(user);db.flush();db.add(Preference(user_id=user.id))
        token=create_token(db,user.id,'invite',1440)
        url=(base_url() or 'http://127.0.0.1:8000').rstrip('/')+'/account/activate?token='+token
        audit(db,actor,'user.invite','user',user.id)
        db.commit()
        send_email(email,'CEDA Innovate — activate your account',
                   'You have been invited to CEDA Innovate. Set your password using this link (expires in 24 hours):\n'+url)
        return go('/admin?invited=1#accounts')

    @app.get('/account/activate')
    def activation_form(request:Request,token:str):
        return render(request,'reset.html',token=token,activation=True,action_url='/account/activate')

    @app.post('/account/activate')
    def activate_account(request:Request,token:str=Form(...),password:str=Form(...),
                         confirm:str=Form(...),db:DbSession=Depends(db_dep)):
        csrf(request);validate_password(password)
        if password!=confirm:raise HTTPException(422,'Passwords do not match')
        user_id=consume_token(db,token,'invite')
        user=db.get(User,user_id)
        if not user or user.is_active is False:raise HTTPException(403)
        user.password_hash=hash_password(password)
        user.verified=True;user.force_password_change=False
        audit(db,user,'account.activate','user',user.id)
        db.commit()
        return go('/login?activated=1')

    @app.post('/ideas/{idea_id}/scorecard')
    async def complete_scorecard(request:Request,idea_id:int,db:DbSession=Depends(db_dep)):
        csrf(request);user=need_user(request,db,('evaluator',))
        idea=db.scalar(select(Idea).where(Idea.id==idea_id).with_for_update())
        if not idea or idea.status!='under_review':
            raise HTTPException(409,'This submission is not open for evaluation.')
        if not db.scalar(select(Assignment.id).where(Assignment.idea_id==idea_id,
                                                     Assignment.evaluator_id==user.id)):
            raise HTTPException(403,'You are not assigned to this evaluation.')
        if db.scalar(select(EvaluationReview.id).where(EvaluationReview.idea_id==idea_id,
                                                       EvaluationReview.evaluator_id==user.id)):
            raise HTTPException(409,'Your evaluation has already been submitted.')
        criteria=list(db.scalars(select(Criterion).where(Criterion.is_active.is_(True)).order_by(Criterion.id)))
        if not criteria or abs(sum(c.weight for c in criteria)-100)>0.01:
            raise HTTPException(409,'The evaluation weights must total 100% before scoring.')
        fields=await request.form()
        recommendation=fields.get('recommendation','')
        notes=str(fields.get('notes','')).strip()
        if recommendation not in ('approve','reject'):
            raise HTTPException(422,'Select an evaluation recommendation.')
        if not 20<=len(notes)<=3000:
            raise HTTPException(422,'Provide a 20–3000 character explanation for your recommendation.')
        if fields.get('confirm')!='yes':
            raise HTTPException(422,'Confirm that you have reviewed the complete scorecard.')
        validated=[]
        for criterion in criteria:
            value=fields.get('score_'+str(criterion.id))
            if not isinstance(value,str) or not re.fullmatch(r'(10|[0-9])',value):
                raise HTTPException(422,'Select a valid score from 0 to 10 for every criterion.')
            comment=fields.get('comment_'+str(criterion.id),'')
            if not isinstance(comment,str) or len(comment)>2000:
                raise HTTPException(422,'Criterion comments must be 2000 characters or fewer.')
            validated.append((criterion,int(value),comment.strip()))
        weighted=round(sum(c.weight*v/100 for c,v,_ in validated),2)
        for c,value,comment in validated:
            existing=db.scalar(select(Score).where(Score.idea_id==idea_id,
                        Score.evaluator_id==user.id,Score.criterion_id==c.id))
            if existing:
                existing.value=value;existing.comment=comment
            else:
                db.add(Score(idea_id=idea_id,evaluator_id=user.id,
                             criterion_id=c.id,value=value,comment=comment))
        db.flush()
        db.add(EvaluationReview(idea_id=idea_id,evaluator_id=user.id,
                                recommendation=recommendation,weighted_score=weighted,notes=notes))
        db.flush()
        audit(db,user,'evaluation.scorecard_submit','idea',idea_id,
              f'{recommendation}: {weighted:.2f}/10, {len(criteria)} criteria')
        if all_reviews_complete(db,idea_id):
            move_idea(db,idea,user,'review_complete','All assigned evaluations completed')
            broadcast(db,'adjudicator',f'{idea.reference} is ready for final adjudication.',f'/ideas/{idea.id}')
        else:
            broadcast(db,'admin',f'An evaluator completed a review for {idea.reference}.',f'/ideas/{idea.id}')
        db.commit()
        return go(f'/ideas/{idea_id}?evaluation=complete')

    @app.post('/ideas/{idea_id}/assessment/research')
    async def refresh_deep_research(request:Request,idea_id:int,consent:str=Form(''),
                                    db:DbSession=Depends(db_dep)):
        csrf(request);user=need_user(request,db,('submitter',))
        idea=db.get(Idea,idea_id)
        if not idea or idea.owner_id!=user.id or idea.status=='draft':
            raise HTTPException(404,'Submission not found.')
        if consent!='yes':raise HTTPException(422,'Please confirm consent for this proposal.')
        rate(db,'ai-research:'+str(user.id),3,1440)
        answers={row.question_key:row.answer for row in db.scalars(select(Idea360Answer).where(Idea360Answer.idea_id==idea_id))}
        if not answers:raise HTTPException(409,'Complete Idea 360 before requesting recommendations.')
        model,text=await request_model_advice(answers)
        profile=db.get(Idea360Profile,idea_id)
        if profile:profile.external_ai_consent=True
        db.add(Idea360Research(idea_id=idea_id,idea_version=idea.version,requested_by=user.id,
                               model_name=model[:150],response_text=text))
        audit(db,user,'idea360.model_advice','idea',idea_id,'Applicant consented to external model request')
        db.commit()
        return go(f'/ideas/{idea_id}/assessment#advanced-guidance')
