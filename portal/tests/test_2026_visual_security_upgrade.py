"""Source-backed release checks for assets, permissions and optional OTP."""
import re
from sqlalchemy import select
from test_complete_workflow import sandbox, new_draft, submit
from app.database import SessionLocal
from app.models import User


def test_landing_photography_referenced_and_files_served(sandbox):
    client, _, _ = sandbox
    page = client.get('/')
    assert page.status_code == 200
    for name in ('cattle-feed','grain-harvest','livestock-investment','field-milking',
                 'agri-transport','cattle-delivery'):
        path=f'/static/img/stories/{name}.webp'
        assert path in page.text
        asset=client.get(path)
        assert asset.status_code == 200
        assert asset.headers['content-type'].startswith('image/webp')
    assert 'visual-stories' in page.text


def test_evaluator_can_browse_all_submitted_ideas_but_cannot_score_unassigned(sandbox):
    client, headers, login = sandbox
    login('applicant')
    idea_id = new_draft(client, headers)
    submit(client, headers, idea_id)
    login('evaluator')
    r=client.get('/ideas/library')
    assert r.status_code == 200
    assert 'Smart community irrigation platform' in r.text
    api = client.get('/api/v1/ideas')
    assert api.status_code == 200
    assert idea_id in [item['id'] for item in api.json()]
    detail=client.get(f'/ideas/{idea_id}')
    assert detail.status_code == 200
    assert 'Read-only idea library access' in detail.text
    assert 'Submit complete evaluation' not in detail.text
    assert client.post(f'/ideas/{idea_id}/assessment/notes',headers=headers,data={
        'step':1,'visibility':'internal','message':'Unassigned reviewer attempt'
    }).status_code == 403
    assert client.post(f'/ideas/{idea_id}/score',headers=headers,data={
        'criterion_id':1, 'value':7
    }).status_code in (403, 409)


def test_super_admin_system_only_and_no_business_process_actions(sandbox):
    client, headers, login = sandbox
    with SessionLocal() as db:
        superuser=db.scalar(select(User).where(User.email=='admin@example.org'))
        superuser.is_super_admin=True
        db.commit()
    login('admin')
    page=client.get('/dashboard')
    assert page.status_code==200
    assert 'System control centre' in page.text
    assert 'System management' in page.text
    status=client.get('/admin/system')
    assert status.status_code==200
    assert 'Platform configuration' in status.text
    assert client.get('/ideas/library').status_code==403
    assert client.get('/reports').status_code==403


def test_two_step_email_login_code_and_replay(sandbox, monkeypatch):
    client, headers, _ = sandbox
    monkeypatch.setenv('LOGIN_OTP_ENABLED','true')
    delivered=[]
    monkeypatch.setattr('app.main.send_email', lambda email, subject, body: delivered.append((email,subject,body)) or True)
    response=client.post('/login',headers=headers,data={
        'email':'applicant@example.org','password':'SecureDemo2026!Alpha'
    }, follow_redirects=False)
    assert response.status_code==303
    assert response.headers['location']=='/login/verify'
    assert 'ceda_pending_login' in client.cookies
    assert 'ceda_session' not in client.cookies
    assert client.get('/dashboard').status_code in (401,403)
    code=re.search(r'code is (\d{6})',delivered[0][2]).group(1)
    bad='000000' if code!='000000' else '999999'
    assert client.post('/login/verify', headers=headers, data={'code':bad}).status_code==401
    right=client.post('/login/verify',headers=headers,data={'code':code},follow_redirects=False)
    assert right.status_code==303
    assert 'ceda_session' in client.cookies
    assert 'ceda_pending_login' not in client.cookies
    assert client.post('/login/verify',headers=headers,data={'code':code}).status_code==401
