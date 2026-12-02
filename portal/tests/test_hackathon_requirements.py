"""Hackathon acceptance tests for application content, opt-in alerts, email, and chat reporting.

The sandbox fixture uses disposable SQLite; no real emails or network calls are made.
"""
from pathlib import Path
from sqlalchemy import select
from test_complete_workflow import sandbox, PASSWORD
from app.database import SessionLocal
from app.models import Content, PortalAsset, User, Preference, Notification, ChatRoom, ChatMessage
from app import services, main as main_module


def test_admin_manages_application_requirements_without_changing_idea360(sandbox):
    client, h, login = sandbox
    login('admin')
    r = client.post('/admin/application-content', headers=h, data={
        'title': 'Required supporting documents',
        'body': 'Please include a proposal PDF and any evidence supporting the market assessment.'
    }, follow_redirects=False)
    assert r.status_code == 303
    with SessionLocal() as db:
        item = db.scalar(select(Content).where(Content.kind == 'application'))
        assert item is not None and item.published
        ident = item.id
    r = client.post('/admin/application-content', headers=h, data={
        'article_id': str(ident), 'title': 'Updated document checklist',
        'body': 'Applicants must review this updated PDF checklist before submitting Idea 360.'
    }, follow_redirects=False)
    assert r.status_code == 303
    login('applicant')
    page = client.get('/intake/new')
    assert page.status_code == 200 and 'Updated document checklist' in page.text
    assert client.get('/faq').status_code == 200
    assert client.post('/admin/application-content', headers=h, data={
        'title': 'Unwanted', 'body': 'This applicant must not publish portal text.'
    }).status_code == 403
    login('admin')
    assert client.post(f'/admin/application-content/{ident}/delete', headers=h,
                       follow_redirects=False).status_code == 303
    login('applicant')
    assert 'Updated document checklist' not in client.get('/intake/new').text


def test_admin_can_replace_pdf_and_public_link_is_stable(sandbox):
    client, h, login = sandbox
    login('admin')
    old = b'%PDF-1.4\nold fixture\n%%EOF'
    new = b'%PDF-1.4\nnew fixture\n%%EOF'
    r = client.post('/admin/assets', headers=h, data={'title': 'Original application form'},
                    files={'file': ('form.pdf', old, 'application/pdf')}, follow_redirects=False)
    assert r.status_code == 303
    with SessionLocal() as db:
        asset = db.scalar(select(PortalAsset))
        assert asset is not None
        asset_id, key = asset.id, asset.storage_key
    r = client.post(f'/admin/assets/{asset_id}/update', headers=h,
                    data={'title': 'Updated application form'},
                    files={'file': ('new_form.pdf', new, 'application/pdf')},
                    follow_redirects=False)
    assert r.status_code == 303
    assert client.get(f'/resources/{asset_id}').content == new
    assert not (main_module.UPLOAD_ROOT / key).exists()
    with SessionLocal() as db:
        assert db.get(PortalAsset, asset_id).title == 'Updated application form'
    login('applicant')
    assert client.post(f'/admin/assets/{asset_id}/update', headers=h,
                       data={'title': 'Not permitted'}).status_code == 403
    assert 'Updated application form' in client.get('/intake/new').text


def test_email_alerts_are_a_free_opt_in_and_in_app_still_works(sandbox, monkeypatch):
    client, h, login = sandbox
    login('applicant')
    calls = []
    monkeypatch.setattr(services, 'send_email', lambda *args: calls.append(args) or True)
    with SessionLocal() as db:
        owner = db.scalar(select(User).where(User.email == 'applicant@example.org'))
        pref = db.get(Preference, owner.id)
        if pref:
            pref.email_updates = False
        db.commit()
        services.notify(db, owner.id, 'An update while unsubscribed')
        db.commit()
    assert not calls
    assert client.get('/alerts').status_code == 200
    r = client.post('/preferences', headers=h, data={'return_to': 'alerts', 'email_updates': 'on'},
                    follow_redirects=False)
    assert r.status_code == 303 and r.headers['location'] == '/alerts?updated=1'
    with SessionLocal() as db:
        owner = db.scalar(select(User).where(User.email == 'applicant@example.org'))
        services.notify(db, owner.id, 'Idea approved')
        db.commit()
        assert db.scalar(select(Notification).where(Notification.text == 'Idea approved'))
    assert calls and calls[-1][0] == 'applicant@example.org'
    client.post('/preferences', headers=h, data={'return_to': 'alerts'}, follow_redirects=False)
    with SessionLocal() as db:
        owner = db.scalar(select(User).where(User.email == 'applicant@example.org'))
        services.notify(db, owner.id, 'After unsubscribe')
        db.commit()
    assert len(calls) == 1


def test_chat_queue_hours_and_reporting(sandbox, monkeypatch):
    client, h, login = sandbox
    monkeypatch.setattr(main_module, 'consultant_hours', lambda: False)
    login('applicant')
    assert client.get('/chat').status_code == 200
    assert 'Agents are not available at the moment' in client.get('/chat').text
    r = client.post('/chat/start', headers=h, follow_redirects=False)
    assert r.status_code == 303
    with SessionLocal() as db:
        room = db.scalar(select(ChatRoom).order_by(ChatRoom.id.desc()))
        room_id = room.id
    events = client.get(f'/api/v1/chat/{room_id}/messages').json()
    assert events['live_hours'] is False
    assert any('not available' in m['text'] for m in events['messages'])
    login('agent')
    assert client.post(f'/chat/{room_id}/claim', headers=h).status_code == 409
    login('admin')
    r = client.get('/reports')
    assert r.status_code == 200 and 'Consultant chat analytics' in r.text
    csv = client.get('/reports/chat.csv')
    assert csv.status_code == 200 and 'First agent response' in csv.text
    login('applicant')
    assert client.get('/reports/chat.csv').status_code == 403


def test_brevo_mail_provider_selected_without_leaking_its_api_key(monkeypatch):
    calls = []
    monkeypatch.setenv('MAIL_PROVIDER', 'brevo')
    monkeypatch.setenv('BREVO_API_KEY', 'test-secret-not-real')
    monkeypatch.setenv('SMTP_FROM', 'verified@example.org')
    original_api_email = services._api_email
    monkeypatch.setattr(services, '_api_email', lambda to, subject, body, provider:
                        calls.append((to, subject, body, provider)) or True)
    assert services.send_email('applicant@example.org', 'Verify email', 'verification token')
    assert calls == [('applicant@example.org', 'Verify email', 'verification token', 'brevo')]
    monkeypatch.delenv('BREVO_API_KEY')
    assert original_api_email('applicant@example.org', 'Hi', 'Body', 'brevo') is False


def test_admin_custom_required_question_is_part_of_live_idea360_form(sandbox):
    import json
    from test_complete_workflow import new_draft, STEP1, STEP2, STEP3, STEP4, STEP5
    from app.models import Idea360Answer
    client, h, login = sandbox
    login('admin')
    response = client.post('/admin/application-fields', headers=h, data={
        'label': 'What proof of demand have you collected?',
        'hint': 'Describe any interviews or customer commitments.',
        'required': 'yes'
    }, follow_redirects=False)
    assert response.status_code == 303
    with SessionLocal() as db:
        question = db.scalar(select(Content).where(Content.kind == 'application_field'))
        assert question and json.loads(question.body)['required'] is True
        field_id = question.id
    login('applicant')
    idea_id = new_draft(client, h)
    for n, form in enumerate((STEP1, STEP2, STEP3, STEP4), 1):
        assert client.post(f'/journey/{idea_id}/{n}', headers=h, data=form,
                           follow_redirects=False).status_code == 303
    page = client.get(f'/journey/{idea_id}/5')
    assert 'What proof of demand' in page.text
    assert f'extra_{field_id}' in page.text
    # Can't bypass the required field by posting directly.
    assert client.post(f'/journey/{idea_id}/5', headers=h, data=STEP5).status_code == 422
    with SessionLocal() as db:
        assert not db.scalar(select(Idea360Answer).where(
            Idea360Answer.idea_id == idea_id, Idea360Answer.question_key == f'extra_{field_id}'))
    approved = {**STEP5, f'extra_{field_id}': 'We interviewed 20 prospective customers in Gaborone.'}
    assert client.post(f'/journey/{idea_id}/5', headers=h, data=approved,
                       follow_redirects=False).status_code == 303
    assessed = client.get(f'/ideas/{idea_id}/assessment')
    assert assessed.status_code == 200
    assert 'We interviewed 20 prospective customers' in assessed.text
    # Existing submitted answers keep their original question label after an admin edit.
    login('admin')
    assert client.post('/admin/application-fields', headers=h, data={
        'field_id': str(field_id), 'label': 'New version of this evidence question',
        'hint': 'Updated text only'
    }, follow_redirects=False).status_code == 303
    login('applicant')
    assessed = client.get(f'/ideas/{idea_id}/assessment')
    assert 'What proof of demand have you collected?' in assessed.text
    assert 'We interviewed 20 prospective customers' in assessed.text


def test_admin_can_customise_active_criteria_with_audit_guard(sandbox):
    from app.models import Criterion, Audit
    client, h, login = sandbox
    login('admin')
    with SessionLocal() as db:
        criterion = db.scalar(select(Criterion).order_by(Criterion.id))
        assert criterion.is_active is True
        cid = criterion.id
    deactivated = client.post(f'/admin/criteria/{cid}/toggle', headers=h,
                              follow_redirects=False)
    assert deactivated.status_code == 303
    with SessionLocal() as db:
        assert db.get(Criterion, cid).is_active is False
        assert db.scalar(select(Audit).where(Audit.action == 'criterion.toggle'))
    reactivated = client.post(f'/admin/criteria/{cid}/toggle', headers=h,
                              follow_redirects=False)
    assert reactivated.status_code == 303
    with SessionLocal() as db:
        assert db.get(Criterion, cid).is_active is True
    login('applicant')
    assert client.post(f'/admin/criteria/{cid}/toggle', headers=h).status_code == 403
