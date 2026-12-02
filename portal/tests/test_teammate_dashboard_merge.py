"""Regression tests for merged teammate dashboard and backend capabilities."""
from sqlalchemy import select

from test_complete_workflow import sandbox, new_draft, STEP1, STEP2, STEP3, STEP4, STEP5
from app.database import SessionLocal
from app.models import Idea, Feedback, StatusEvent, User, now, Preference


def test_empty_dashboard_shows_teammate_ui_and_security_navigation(sandbox):
    client, headers, login = sandbox
    login('applicant')
    response = client.get('/dashboard')
    assert response.status_code == 200
    html = response.text
    for marker in ('Have an idea worth exploring?', 'Submit an idea',
                   'Idea 360', 'Free alerts when your ideas move',
                   '/account/password', '/account/profile', '/chat'):
        assert marker in html
    assert 'Traceback' not in html
    assert client.get('/intake/new').status_code == 200


def test_dashboard_resumes_draft_and_supports_multiple_owned_ideas(sandbox):
    client, headers, login = sandbox
    login('applicant')
    first = new_draft(client, headers)
    for n, fields in enumerate((STEP1, STEP2, STEP3), 1):
        assert client.post(f'/journey/{first}/{n}', data=fields, headers=headers,
                           follow_redirects=False).status_code == 303
    second = new_draft(client, headers)
    selected = client.get(f'/dashboard?idea={first}')
    assert selected.status_code == 200
    assert f'/journey/{first}/4' in selected.text
    assert 'Idea 360 readiness' in selected.text
    assert f'/dashboard?idea={second}' in selected.text
    assert 'Decision pending' not in selected.text
    assert 'estimated from similar ideas' not in selected.text.lower()
    # The selector cannot leak another applicant's information.
    login('other')
    page = client.get(f'/dashboard?idea={first}')
    assert page.status_code == 200
    with SessionLocal() as db:
        idea = db.get(Idea, first)
    assert idea.reference not in page.text


def test_feedback_requested_dashboard_allows_reply_without_invented_deadline(sandbox):
    client, headers, login = sandbox
    login('applicant')
    idea_id = new_draft(client, headers)
    for n, fields in enumerate((STEP1, STEP2, STEP3, STEP4, STEP5), 1):
        assert client.post(f'/journey/{idea_id}/{n}', headers=headers,
                           data=fields, follow_redirects=False).status_code == 303
    with SessionLocal() as db:
        idea = db.get(Idea, idea_id)
        idea.status = 'feedback_requested'
        staff = db.scalar(select(User).where(User.role == 'evaluator'))
        db.add(StatusEvent(idea_id=idea.id, from_status='submitted',
                           to_status='feedback_requested', actor_id=staff.id,
                           note='Please provide more market evidence.'))
        db.add(Feedback(idea_id=idea.id, author_id=staff.id,
                        message='Please provide more market evidence.'))
        db.commit()
    page = client.get('/dashboard')
    assert page.status_code == 200
    assert 'Please provide more market evidence.' in page.text
    assert 'Respond now' in page.text
    assert 'Edit and resubmit' in page.text
    assert 'Reply by ' not in page.text  # No official response SLA in the brief.
    r = client.post(f'/ideas/{idea_id}/feedback', headers=headers,
                    data={'message': 'I can provide market research evidence.'},
                    follow_redirects=False)
    assert r.status_code == 303
    with SessionLocal() as db:
        assert db.scalar(select(Feedback.id).where(Feedback.message ==
                         'I can provide market research evidence.'))


def test_dashboard_alert_subscription_persists_and_staff_roles_are_separate(sandbox):
    client, headers, login = sandbox
    login('applicant')
    r = client.post('/preferences', headers=headers,
                    data={'email_updates': 'on', 'return_to': 'dashboard'},
                    follow_redirects=False)
    assert r.status_code == 303 and r.headers['location'] == '/dashboard'
    with SessionLocal() as db:
        person = db.scalar(select(User).where(User.email == 'applicant@example.org'))
        assert db.get(Preference, person.id).email_updates is True
    assert 'name="email_updates" checked' in client.get('/dashboard').text
    for role in ('admin', 'evaluator', 'adjudicator', 'agent'):
        login(role)
        response = client.get('/dashboard')
        assert response.status_code == 200, role
        assert 'Idea 360 readiness' not in response.text
        assert client.get('/intake/new').status_code == 403
