"""Portal security, chat queue, domain grounding and PDF regression tests.

All tests use the disposable SQLite fixture from test_complete_workflow and
never connect to the user's MySQL Workbench/Server installation.
"""
import re
from pathlib import Path
from sqlalchemy import select
from test_complete_workflow import sandbox, new_draft, submit, STEP1, PASSWORD
from app.database import SessionLocal
from app.models import User, Idea, ChatRoom, ChatNotice
from app.idea360_adviser import advice_for, find_proposal_topics


def test_verified_registration_and_no_login_bypass(sandbox):
    client, h, sign_in = sandbox

    email = 'v4applicant@example.org'

    # Register a new applicant
    r = client.post(
        '/register',
        headers=h,
        data={
            'first_name': 'Kabo',
            'last_name': 'Dube',
            'email': email,
            'phone': '',
            'password': PASSWORD,
            'confirm': PASSWORD,
            'agree': 'yes'
        },
        follow_redirects=False
    )

    # Registration should succeed without email verification
    assert r.status_code == 303
    assert r.headers['location'] == '/login?registered=1'

    # Check that the account exists and is active
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == email))

        assert u is not None
        assert u.role == 'submitter'
        assert u.verified is True
        assert u.is_active is True

    # Incorrect password must still be rejected
    wrong_login = client.post(
        '/login',
        headers=h,
        data={
            'email': email,
            'password': 'IncorrectPassword123!'
        },
        follow_redirects=False
    )

    assert wrong_login.status_code == 401

    # Correct password allows immediate login
    r = client.post(
        '/login',
        headers=h,
        data={
            'email': email,
            'password': PASSWORD
        },
        follow_redirects=False
    )

    assert r.status_code == 303
    assert r.headers['location'] == '/dashboard'

    # New applicant can access their dashboard
    assert client.get('/dashboard').status_code == 200

    # Applicant must not access the administrator dashboard
    assert client.get('/admin').status_code == 403



def test_staff_dashboard_and_immutable_workspace_brand(sandbox):
    client,h,login=sandbox
    for staff in ['admin','evaluator','adjudicator','agent']:
        login(staff)
        page=client.get('/dashboard')
        assert page.status_code==200
        assert 'href="/intake/new"' not in page.text
        assert 'brand brand-sidebar" href="/"' not in page.text
        assert client.get('/',follow_redirects=False).headers['location']=='/dashboard'
        assert client.get('/intake/new').status_code==403
    login('applicant')
    assert 'href="/intake/new"' in client.get('/dashboard').text
    assert 'brand brand-sidebar" href="/"' not in client.get('/dashboard').text


def test_real_queue_claim_auto_help_and_private_status(sandbox,monkeypatch):
    from app import main
    client,h,login=sandbox
    monkeypatch.setattr(main,'consultant_hours',lambda:True)
    login('applicant')
    r=client.post('/chat/start',headers=h,follow_redirects=False)
    assert r.status_code==303
    with SessionLocal() as db:
        room=db.scalar(select(ChatRoom).order_by(ChatRoom.id.desc()))
        assert room.state=='waiting'
        room_id=room.id
    r=client.get(f'/api/v1/chat/{room_id}/messages')
    assert r.status_code==200 and r.json()['position']==1
    assert any(m['kind']=='system' for m in r.json()['messages'])
    r=client.post(f'/chat/{room_id}/send',headers=h,data={'message':'How do I reset my password?'},follow_redirects=False)
    assert r.status_code==303
    messages=client.get(f'/api/v1/chat/{room_id}/messages').json()['messages']
    assert any('Forgot password' in m['text'] and m['kind']=='system' for m in messages)
    login('evaluator')
    assert client.get(f'/chat/{room_id}').status_code==403
    login('agent')
    assert client.get('/chat').status_code==200
    r=client.post(f'/chat/{room_id}/claim',headers=h,follow_redirects=False)
    assert r.status_code==303, r.text[:200]
    with SessionLocal() as db:
        room=db.get(ChatRoom,room_id)
        assert room.state=='active' and room.agent_id
    assert client.post(f'/chat/{room_id}/send',headers=h,data={'message':'I can assist with verification.'},follow_redirects=False).status_code==303
    login('applicant')
    state=client.get(f'/api/v1/chat/{room_id}/messages').json()
    assert state['position'] is None and state['agent_connected'] is True
    assert any('now connected with' in m['text'] for m in state['messages'])
    assert any('I can assist' in m['text'] for m in state['messages'])
    assert client.post(f'/chat/{room_id}/close',headers=h,follow_redirects=False).status_code==303
    assert client.get(f'/api/v1/chat/{room_id}/messages').json()['state']=='closed'


def test_fifo_waiting_cannot_be_skipped(sandbox,monkeypatch):
    from app import main
    client,h,login=sandbox
    monkeypatch.setattr(main,'consultant_hours',lambda:True)
    login('applicant');client.post('/chat/start',headers=h,follow_redirects=False)
    with SessionLocal() as db:
        own_id=db.scalar(select(ChatRoom.id).order_by(ChatRoom.id.desc()))
        other=db.scalar(select(User).where(User.email=='other@example.org'))
        queue=ChatRoom(user_id=other.id,state='waiting');db.add(queue);db.commit()
        last_id=queue.id
    login('agent')
    assert client.post(f'/chat/{last_id}/claim',headers=h,follow_redirects=False).status_code==409
    assert client.post(f'/chat/{own_id}/claim',headers=h,follow_redirects=False).status_code==303


def test_livestock_advice_does_not_assume_irrigation():
    data={'title':'Smart cattle weight tracking', 'sector':'agriculture',
          'problem':'Cattle farmers lack accurate health and weight records for their animals.',
          'solution':'Mobile sensors and digital herd records help farmers monitor cattle health.',
          'evidence':'interviews','competitors':'manual','permits':'unsure'}
    advice=advice_for(data)
    assert 'Livestock and animal farming' in advice['sector_focus']
    assert 'livestock-related' in ' '.join(advice['actions'])
    assert 'irrigation' not in ' '.join(advice['actions']+advice['gaps']+advice['review_questions']).lower()
    data['title']='Solar crop irrigation monitor'
    data['solution']='Sensors alert farmers when irrigation is needed.'
    assert 'Water management and irrigation' in find_proposal_topics(data)


def test_pdf_report_owner_only_and_actual_download(sandbox):
    client,h,login=sandbox
    login('applicant');idea_id=new_draft(client,h);submit(client,h,idea_id)
    r=client.get(f'/ideas/{idea_id}/assessment.pdf')
    assert r.status_code==200 and r.content.startswith(b'%PDF-')
    assert r.headers['content-type'].startswith('application/pdf')
    assert len(r.content)>1500
    login('other')
    assert client.get(f'/ideas/{idea_id}/assessment.pdf').status_code==404


def test_landing_restores_original_photo_free_layout_and_account_manager(sandbox):
    client,h,login=sandbox
    landing=client.get('/').text
    assert 'Turn your ideas into' in landing
    assert 'APPLICATION TRACKER' in landing
    assert 'Submit with confidence' in landing
    for name in ['collaboration','smart-farming','clean-energy','innovation-studio']:
        assert f'/static/img/{name}.webp' not in landing
        assert client.get(f'/static/img/{name}.webp').status_code==404
    login('admin')
    page=client.get('/admin').text
    assert 'account-search' not in page and 'account-dialog' not in page
    assert 'Support agents' in page
    assert 'Review your submission' not in page


def test_administrator_can_publish_and_unpublish_verified_help_content(sandbox):
    client,h,login=sandbox
    login('applicant')
    payload={'kind':'regulator','title':'Official authority contact',
             'body':'Consult the published authority website for current contact details.'}
    assert client.post('/admin/help/articles',headers=h,data=payload).status_code==403
    login('admin')
    r=client.post('/admin/help/articles',headers=h,data=payload,follow_redirects=False)
    assert r.status_code==303
    from app.models import Content
    with SessionLocal() as db:
        article=db.scalar(select(Content).where(Content.title=='Official authority contact'))
        assert article and article.kind=='regulator' and article.published
        article_id=article.id
    assert 'Official authority contact' in client.get('/faq').text
    assert client.post(f'/admin/help/articles/{article_id}/delete',headers=h,follow_redirects=False).status_code==303
    assert 'Official authority contact' not in client.get('/faq').text
