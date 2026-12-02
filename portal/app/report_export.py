"""Access-controlled PDF Idea 360 reports, rendered entirely on the FastAPI server."""
import io
import json
from xml.sax.saxutils import escape
from fastapi import Request, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether
from .models import StatusEvent, Idea, Idea360Snapshot, Idea360Answer
from .journey import STEPS, FIELDS, choice_label


def make_report(idea,report,answers):
    buffer=io.BytesIO()
    doc=SimpleDocTemplate(buffer,pagesize=A4,leftMargin=20*mm,rightMargin=20*mm,
                          topMargin=18*mm,bottomMargin=17*mm,title=f'CEDA Innovate - {idea.reference}')
    ss=getSampleStyleSheet();ss.add(ParagraphStyle(name='CedTitle',parent=ss['Heading1'],fontName='Helvetica-Bold',fontSize=19,textColor=colors.HexColor('#50362c'),leading=23,spaceAfter=9))
    ss.add(ParagraphStyle(name='CedSection',parent=ss['Heading2'],fontSize=11,leading=16,textColor=colors.HexColor('#d65316'),spaceBefore=15,spaceAfter=8))
    ss.add(ParagraphStyle(name='CedBody',parent=ss['BodyText'],fontSize=9,leading=14,spaceAfter=7))
    ss.add(ParagraphStyle(name='CedSmall',parent=ss['BodyText'],fontSize=8,leading=11,textColor=colors.HexColor('#6f655f'),spaceAfter=7))
    story=[Paragraph('CEDA INNOVATE',ss['CedSmall']),Paragraph('Idea 360 assessment',ss['CedTitle']),
           Paragraph(escape(idea.reference)+' • '+escape(idea.title),ss['CedBody']),
           Paragraph('Applicant: '+escape(idea.owner.first_name+' '+idea.owner.last_name),ss['CedBody']),
           Paragraph('Status: '+escape(idea.status.replace('_',' ').title()),ss['CedSmall'])]
    def paragraph(label,value):
        text=str(value if value not in (None,'') else 'Not provided')[:4500]
        story.append(Paragraph('<b>'+escape(label)+':</b> '+escape(text).replace('\n','<br/>'),ss['CedBody']))
    for step in STEPS:
        story.append(Paragraph(f'{step["id"]}. '+escape(step['title']),ss['CedSection']))
        for field in FIELDS[step['id']]:
            if answers.get(field):
                value=choice_label(field,answers[field]) if field in ('sector','customers','competitors','evidence','channel','location','project_months','main_risk','permits') else answers[field]
                paragraph(field.replace('_',' ').capitalize(),value)
    if report:
        story.append(Paragraph('Financial snapshot · BWP',ss['CedSection']))
        for k,label in [('capital','Startup investment'),('available','Available funding'),('funding_gap','Funding gap'),
                        ('monthly_revenue','Monthly revenue'),('monthly_cost','Monthly expenses'),('monthly_cash','Monthly operating balance'),('payback_months','Indicative payback in months')]:
            if k in report:paragraph(label,report[k])
        for r in report.get('risks',[]):
            paragraph(r.get('title','Risk'),r.get('detail',''))
        adviser=report.get('adviser') or {}
        if adviser:
            story.append(Paragraph('Idea 360 recommendations',ss['CedSection']))
            paragraph('Focus',adviser.get('sector_focus',''))
            for label,key in [('Strengths','strengths'),('Evidence gaps','gaps'),('Next steps','actions'),('Review questions','review_questions')]:
                if adviser.get(key):
                    story.append(Paragraph(label,ss['CedSection']))
                    for i,item in enumerate(adviser[key][:9],start=1):
                        story.append(Paragraph(str(i)+'. '+escape(str(item)),ss['CedBody']))
        paragraph('Important',report.get('assumptions','Applicant-supplied estimates, subject to verification.'))
    story.append(Spacer(1,9*mm))
    story.append(Paragraph("This report summarises the applicant's information and supporting development guidance. It does not represent a funding approval or an adjudication outcome.",ss['CedSmall']))
    def decorate(canvas,document):
        canvas.saveState();canvas.setStrokeColor(colors.HexColor('#e8e1d9'));canvas.line(20*mm,14*mm,190*mm,14*mm)
        canvas.setFont('Helvetica',8);canvas.setFillColor(colors.HexColor('#857c76'))
        canvas.drawString(20*mm,10*mm,'CEDA Innovate · Idea 360');canvas.drawRightString(190*mm,10*mm,f'Page {document.page}')
        canvas.restoreState()
    doc.build(story,onFirstPage=decorate,onLaterPages=decorate)
    buffer.seek(0)
    return buffer


def install(app,need_user,db_dep,can_access_idea):
    @app.get('/ideas/{idea_id}/certificate/{kind}')
    def certificate(request: Request, idea_id: int, kind: str, db: DbSession = Depends(db_dep)):
        user = need_user(request, db, ('submitter', 'admin', 'adjudicator'))
        idea = db.get(Idea, idea_id)
        if (kind not in ('approved', 'awarded') or not idea or not can_access_idea(db, user, idea)
                or idea.status not in ('approved', 'awarded') or (kind == 'awarded' and idea.status != kind)):
            raise HTTPException(404)
        decision = db.scalar(select(StatusEvent).where(StatusEvent.idea_id == idea_id,
                             StatusEvent.to_status == kind).order_by(StatusEvent.id.desc()).limit(1))
        if not decision:
            raise HTTPException(409, 'A recorded decision is required to issue a certificate')
        buffer = io.BytesIO()
        styles = getSampleStyleSheet()
        title = 'Certificate of approval' if kind == 'approved' else 'Certificate of award'
        lines = [('Heading2', 'CEDA Innovate'), ('Title', title),
                 ('Heading2', idea.owner.first_name + ' ' + idea.owner.last_name),
                 ('BodyText', idea.title), ('BodyText', 'Application reference: ' + idea.reference),
                 ('BodyText', 'Decision date: ' + decision.created_at.strftime('%d %B %Y')),
                 ('BodyText', 'Decision record: ' + str(decision.id))]
        SimpleDocTemplate(buffer, pagesize=A4, topMargin=40*mm).build(
            [Paragraph(escape(value), styles[style]) for style, value in lines])
        buffer.seek(0)
        return StreamingResponse(buffer, media_type='application/pdf', headers={
            'Content-Disposition': f'attachment; filename="{idea.reference}-{kind}.pdf"'})

    @app.get('/ideas/{idea_id}/assessment.pdf')
    def download_assessment(request:Request,idea_id:int,db:DbSession=Depends(db_dep)):
        user=need_user(request,db,('submitter','evaluator','adjudicator','admin'))
        idea=db.get(Idea,idea_id)
        if not idea or idea.status=='draft' or not can_access_idea(db,user,idea):
            raise HTTPException(404,'Assessment not found')
        snapshot=db.scalar(select(Idea360Snapshot).where(Idea360Snapshot.idea_id==idea_id).order_by(Idea360Snapshot.id.desc()))
        if not snapshot:raise HTTPException(404,'Assessment report not available')
        answers={a.question_key:a.answer for a in db.scalars(select(Idea360Answer).where(Idea360Answer.idea_id==idea_id))}
        stream=make_report(idea,json.loads(snapshot.report_json),answers)
        return StreamingResponse(stream,media_type='application/pdf',headers={
             'Content-Disposition':f'attachment; filename="{idea.reference}-Idea360.pdf"','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
