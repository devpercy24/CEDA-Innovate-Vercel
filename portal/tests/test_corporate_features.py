"""Regression coverage for one-step scorecard, account governance and proposal guidance."""
import io
import re
from pathlib import Path
from PIL import Image
from sqlalchemy import select, func
from test_complete_workflow import sandbox, new_draft, submit, PASSWORD, STEP1, STEP2, STEP3, STEP4, STEP5
from app.models import (User, Idea, Criterion, Score, EvaluationReview, Audit,
                        Idea360Snapshot, Idea360Research)
from app.database import SessionLocal
from app.security import hash_password


def build_review_case(client,h,login):
    login('applicant');idea_id=new_draft(client,h);submit(client,h,idea_id)
    login('admin')
    with SessionLocal() as db:
        evaluator=db.scalar(select(User).where(User.email=='evaluator@example.org'))
    assigned=client.post(f'/ideas/{idea_id}/assign',headers=h,data={'evaluator_id':evaluator.id},follow_redirects=False)
    assert assigned.status_code==303
    login('evaluator')
    return idea_id


def test_scorecard_submits_every_criterion_atomically(sandbox):
    client,h,login=sandbox
    idea_id=build_review_case(client,h,login)
    page=client.get(f'/ideas/{idea_id}')
    assert page.status_code==200 and 'Submit complete evaluation' in page.text
    with SessionLocal() as db:
        ids=[c.id for c in db.scalars(select(Criterion).order_by(Criterion.id))]
    form={f'score_{cid}':str(value) for cid,value in zip(ids,[8,7,6,9])}
    form.update({'recommendation':'approve','notes':'The pilot looks realistic but customer adoption needs supporting evidence.','confirm':'yes'})
    bad=dict(form);bad[f'score_{ids[0]}']='11'
    assert client.post(f'/ideas/{idea_id}/scorecard',headers=h,data=bad).status_code==422
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Score))==0
    ok=client.post(f'/ideas/{idea_id}/scorecard',headers=h,data=form,follow_redirects=False)
    assert ok.status_code==303,ok.text
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Score))==4
        review=db.scalar(select(EvaluationReview).where(EvaluationReview.idea_id==idea_id))
        assert review and review.weighted_score==7.5 and review.recommendation=='approve'
        assert db.get(Idea,idea_id).status=='review_complete'
        assert db.scalar(select(func.count()).select_from(Audit).where(Audit.action=='evaluation.scorecard_submit'))==1
    assert client.post(f'/ideas/{idea_id}/scorecard',headers=h,data=form).status_code==409


def test_profile_photo_and_server_side_permissions(sandbox):
    client,h,login=sandbox;login('applicant')
    result=client.post('/account/profile',headers=h,data={'first_name':'New','last_name':'Name',
                         'phone':'+267 71234567','address':'Gaborone'},follow_redirects=False)
    assert result.status_code==303
    with SessionLocal() as db:
        user=db.scalar(select(User).where(User.email=='applicant@example.org'))
        assert user.first_name=='New' and user.address=='Gaborone'
    bad=client.post('/account/avatar',headers=h,files={'file':('photo.jpg',b'not-an-image','image/jpeg')})
    assert bad.status_code==422
    photo=io.BytesIO();Image.new('RGB',(150,150),(155,96,40)).save(photo,format='PNG')
    ok=client.post('/account/avatar',headers=h,files={'file':('photo.png',photo.getvalue(),'image/png')},follow_redirects=False)
    assert ok.status_code==303
    uploaded=client.get('/account/avatar')
    assert uploaded.status_code==200 and uploaded.content.startswith(b'\xff\xd8\xff')
    login('evaluator')
    assert client.get('/account/avatar').status_code==404
    assert client.post('/account/profile',headers=h,data={'first_name':'', 'last_name':'X'}).status_code==422


def test_super_admin_authority_and_invite_flow(sandbox):
    client,h,login=sandbox
    with SessionLocal() as db:
        super_user=User(first_name='Super',last_name='Admin',email='super@example.org',
              role='admin',verified=True,is_super_admin=True,password_hash=hash_password(PASSWORD))
        db.add(super_user);db.commit()
        admin_id=db.scalar(select(User.id).where(User.email=='admin@example.org'))
        applicant_id=db.scalar(select(User.id).where(User.email=='applicant@example.org'))
        super_id=super_user.id
    login('admin')
    assert client.post(f'/admin/users/{applicant_id}/role',headers=h,data={'role':'evaluator'}).status_code==403
    assert client.post(f'/admin/users/{super_id}/status',headers=h,data={'enabled':'no'}).status_code==403
    login('super')
    assert 'Super administrator' in client.get('/admin').text
    assert client.post(f'/admin/users/{applicant_id}/role',headers=h,data={'role':'evaluator'},follow_redirects=False).status_code==303
    assert client.post(f'/admin/users/{super_id}/role',headers=h,data={'role':'submitter'}).status_code==403
    with SessionLocal() as db:
        assert db.get(User,applicant_id).role=='evaluator'
        assert db.get(User,super_id).role=='admin'
    response=client.post('/admin/applicants/invite',headers=h,data={
        'first_name':'Invite','last_name':'Applicant','email':'new-invite@example.org'},follow_redirects=False)
    assert response.status_code==303,response.text
    with SessionLocal() as db:
        invited=db.scalar(select(User).where(User.email=='new-invite@example.org'))
        assert invited and not invited.verified
    outbox=Path(__file__).resolve().parents[1]/'instance'/'mail_outbox'
    files=sorted(outbox.glob('*.txt'),key=lambda file:file.stat().st_mtime_ns)
    matches=[f.read_text(encoding='utf-8') for f in files if 'new-invite@example.org' in f.read_text(encoding='utf-8')]
    assert matches
    token=re.search(r'/account/activate\?token=([^\s]+)',matches[-1]).group(1)
    assert client.get('/account/activate?token='+token).status_code==200
    new='NewApplicant2026!Strong'
    res=client.post('/account/activate',headers=h,data={'token':token,'password':new,'confirm':new},follow_redirects=False)
    assert res.status_code==303
    with SessionLocal() as db:
        assert db.scalar(select(User).where(User.email=='new-invite@example.org')).verified
    assert client.post('/account/activate',headers=h,data={'token':token,'password':new,'confirm':new}).status_code==400
    login('super')
    assert client.get('/dashboard').status_code==200


def test_idea360_adviser_is_sector_specific_and_model_opt_in(sandbox):
    client,h,login=sandbox;login('applicant')
    idea_id=new_draft(client,h)
    assert client.post(f'/journey/{idea_id}/1',headers=h,data=STEP1,follow_redirects=False).status_code==303
    assert 'Water management and irrigation' in client.get(f'/journey/{idea_id}/2').text
    for stage,form in [(2,STEP2),(3,STEP3),(4,STEP4),(5,STEP5)]:
        assert client.post(f'/journey/{idea_id}/{stage}',headers=h,data=form,follow_redirects=False).status_code==303
    report=client.get(f'/ideas/{idea_id}/assessment')
    assert report.status_code==200 and 'Water management and irrigation' in report.text
    assert 'Water availability' in report.text or 'water access' in report.text.lower()
    # No model endpoint configured: no upload-to-external-model button is displayed.
    assert 'Explore more improvements' not in report.text
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Idea360Research))==0


def test_team_assignment_is_single_transaction(sandbox):
    client,h,login=sandbox
    login('applicant');idea_id=new_draft(client,h);submit(client,h,idea_id)
    with SessionLocal() as db:
        from app.models import Assignment
        existing=db.scalar(select(User.id).where(User.email=='evaluator@example.org'))
        second=User(first_name='Second',last_name='Reviewer',email='second@reviewer.org',
                    role='evaluator',verified=True,password_hash=hash_password(PASSWORD))
        db.add(second);db.commit();second_id=second.id
    login('admin')
    page=client.get(f'/ideas/{idea_id}')
    assert 'Assign selected evaluators' in page.text
    fail=client.post(f'/ideas/{idea_id}/assign-team',headers=h,
                     data={'evaluator_ids':[str(existing),'-999']})
    assert fail.status_code==422
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Assignment))==0
    ok=client.post(f'/ideas/{idea_id}/assign-team',headers=h,
                   data={'evaluator_ids':[str(existing),str(second_id)]},follow_redirects=False)
    assert ok.status_code==303,ok.text
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Assignment))==2
        assert db.get(Idea,idea_id).status=='under_review'
