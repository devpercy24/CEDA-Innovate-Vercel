
"""Disposable-database integration suite; never connects to a user's MySQL server."""

import os
import tempfile
import re
from pathlib import Path

os.environ['DATABASE_URL'] = 'sqlite:///' + tempfile.mktemp(
    prefix='ceda_final_test_', suffix='.db'
)
os.environ['APP_ENV'] = 'local'
os.environ['LOCAL_DEV_AUTO_VERIFY'] = 'false'
os.environ['APP_SECRET'] = 'ceda_test_only_secret_abc123_b68beaf1ca1ad3ce10db7b2a'

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.database import Base, SessionLocal, engine
from app.models import (
    User, Idea, IdeaJourney, Idea360Answer, Idea360Snapshot,
    Notification, Criterion, EvaluationReview
)
from app.security import hash_password

PASSWORD = 'SecureDemo2026!Alpha'

STEP1 = {
    'title': 'Smart community irrigation platform',
    'sector': 'agriculture',
    'problem': 'Small farms struggle to use scarce water efficiently across changing seasons.',
    'solution': 'Sensor guided irrigation helps farmers apply the right amount of water.'
}
STEP2 = {
    'customers': 'farmers',
    'competitors': 'manual',
    'evidence': 'interviews',
    'channel': 'direct',
    'location': 'kweneng',
    'water_source': 'borehole',
    'land_access': 'leased'
}
STEP3 = {
    'project_months': '12',
    'team_size': '2-5',
    'main_risk': 'environment',
    'permits': 'unsure'
}
STEP4 = {
    'startup_cost': '150000',
    'funding_available': '35000',
    'monthly_revenue': '22000',
    'monthly_cost': '12000'
}
STEP5 = {
    'impact': 'Support small farms to reduce wasted irrigation water and build more reliable harvests.',
    'agree': 'yes'
}


@pytest.fixture
def sandbox():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

    with SessionLocal() as db:
        for role, name in [
            ('submitter', 'applicant'),
            ('submitter', 'other'),
            ('admin', 'admin'),
            ('evaluator', 'evaluator'),
            ('adjudicator', 'adjudicator'),
            ('agent', 'agent')
        ]:
            db.add(User(
                first_name=name.title(),
                last_name='Demo',
                email=name + '@example.org',
                role=role,
                password_hash=hash_password(PASSWORD),
                verified=True
            ))

        for name, weight in [
            ('Strategic alignment', 25),
            ('Originality', 25),
            ('Feasibility', 25),
            ('Expected impact', 25)
        ]:
            db.add(Criterion(name=name, weight=weight))

        db.commit()

    with TestClient(app) as client:
        client.get('/login')
        hdr = {'X-CSRF-Token': client.cookies['ceda_csrf']}

        def sign_in(name):
            client.post('/logout', headers=hdr, follow_redirects=False)
            response = client.post(
                '/login',
                headers=hdr,
                data={
                    'email': name + '@example.org',
                    'password': PASSWORD
                },
                follow_redirects=False
            )
            assert response.status_code == 303, (name, response.text)

        yield client, hdr, sign_in


def new_draft(client, headers):
    response = client.post(
        '/ideas/new', headers=headers, follow_redirects=False
    )
    assert response.status_code == 303, response.text

    with SessionLocal() as db:
        return db.scalar(select(Idea.id).order_by(Idea.id.desc()))


def submit(client, headers, idea_id):
    for n, form in enumerate(
        (STEP1, STEP2, STEP3, STEP4, STEP5), start=1
    ):
        response = client.post(
            f'/journey/{idea_id}/{n}',
            headers=headers,
            data=form,
            follow_redirects=False
        )
        assert response.status_code == 303, (
            n, response.status_code, response.text[:400]
        )


def test_landing_logo_idea360_and_separate_dashboards(sandbox):
    client, headers, login = sandbox

    assert '/static/img/ceda-logo.webp' in client.get('/').text
    assert 'Idea 360' in client.get('/').text
    assert client.get('/intake/new').status_code == 401
    assert client.get('/ideas/new', follow_redirects=False).status_code == 303
    assert client.get('/static/img/ceda-logo.webp').status_code == 200

    for name, keyword in [
        ('applicant', 'Submit an idea'),
        ('admin', 'Administration workspace'),
        ('evaluator', 'Evaluator workspace'),
        ('adjudicator', 'Adjudication workspace'),
        ('agent', 'Consultant workspace')
    ]:
        login(name)
        page = client.get('/dashboard').text
        assert keyword in page
        assert 'Sign out' in page
        assert 'ceda-logo.webp' in page


def test_locked_steps_and_complete_submission(sandbox):
    client, h, login = sandbox
    login('applicant')
    idea_id = new_draft(client, h)

    with SessionLocal() as db:
        assert db.get(Idea, idea_id).status == 'draft'
        assert db.get(IdeaJourney, idea_id).current_step == 1

    response = client.get(
        f'/journey/{idea_id}/5', follow_redirects=False
    )
    assert response.status_code == 303
    assert response.headers['location'].endswith('/1')

    assert client.post(
        f'/journey/{idea_id}/5', headers=h, data=STEP5
    ).status_code == 409

    assert client.post(
        f'/journey/{idea_id}/1', data=STEP1
    ).status_code == 403

    bad = dict(STEP1, sector='injected_sector')
    assert client.post(
        f'/journey/{idea_id}/1', headers=h, data=bad
    ).status_code == 422

    response = client.post(
        f'/journey/{idea_id}/1',
        headers=h,
        data=STEP1,
        follow_redirects=False
    )
    assert response.status_code == 303
    assert client.get(f'/journey/{idea_id}/2').status_code == 200
    assert 'Agriculture-specific checks' in client.get(
        f'/journey/{idea_id}/2'
    ).text

    assert client.post(
        f'/journey/{idea_id}/3', headers=h, data=STEP3
    ).status_code == 409

    for n, values in [
        (2, STEP2), (3, STEP3), (4, STEP4), (5, STEP5)
    ]:
        response = client.post(
            f'/journey/{idea_id}/{n}',
            headers=h,
            data=values,
            follow_redirects=False
        )
        assert response.status_code == 303, (
            n, response.text[:500]
        )

    with SessionLocal() as db:
        idea = db.get(Idea, idea_id)
        assert idea.status == 'submitted'
        assert idea.impact == STEP5['impact']
        assert db.get(IdeaJourney, idea_id).completed_at is not None
        assert len(list(db.scalars(
            select(Idea360Answer).where(Idea360Answer.idea_id == idea_id)
        ))) == 21
        assert db.scalar(
            select(Idea360Snapshot).where(
                Idea360Snapshot.idea_id == idea_id
            )
        )

    response = client.get(f'/ideas/{idea_id}/assessment')
    assert response.status_code == 200
    assert '115,000.00' in response.text
    assert '10,000.00' in response.text
    assert 'application' not in client.get('/').text[:200]

    assert client.post(
        f'/journey/{idea_id}/5', headers=h, data=STEP5
    ).status_code == 404


def test_owner_isolation_reviewer_visibility_and_adjudication(sandbox):
    client, h, login = sandbox
    login('applicant')
    idea_id = new_draft(client, h)

    login('admin')
    assert client.get(
        f'/ideas/{idea_id}/assessment'
    ).status_code == 404
    assert client.get('/api/v1/ideas').json() == []

    login('applicant')
    submit(client, h, idea_id)

    login('other')
    assert client.get(
        f'/ideas/{idea_id}/assessment'
    ).status_code == 404
    assert client.post(
        f'/ideas/{idea_id}/assessment/notes',
        headers=h,
        data={
            'step': 1,
            'visibility': 'applicant',
            'message': 'Good proposal progress'
        }
    ).status_code == 403

    login('evaluator')
    assert client.get(f'/ideas/{idea_id}/assessment').status_code == 200
    assert client.post(f'/ideas/{idea_id}/assessment/notes', headers=h, data={
        'step': 1, 'visibility': 'internal', 'message': 'Unassigned reviewer must not write.'
    }).status_code == 403

    with SessionLocal() as db:
        evaluator_id = db.scalar(
            select(User.id).where(
                User.email == 'evaluator@example.org'
            )
        )
        criteria = list(db.scalars(select(Criterion.id)))

    login('admin')
    assert client.get(
        f'/ideas/{idea_id}/assessment'
    ).status_code == 200

    response = client.post(
        f'/ideas/{idea_id}/assign',
        headers=h,
        data={'evaluator_id': evaluator_id},
        follow_redirects=False
    )
    assert response.status_code == 303

    login('evaluator')
    assert client.get(
        f'/ideas/{idea_id}/assessment'
    ).status_code == 200

    response = client.post(
        f'/ideas/{idea_id}/assessment/notes',
        headers=h,
        data={
            'step': 2,
            'visibility': 'applicant',
            'message': 'Please validate seasonal irrigation demand.'
        },
        follow_redirects=False
    )
    assert response.status_code == 303

    assert client.post(
        f'/ideas/{idea_id}/review',
        headers=h,
        data={'recommendation': 'approve'}
    ).status_code == 409

    for criterion_id in criteria:
        response = client.post(
            f'/ideas/{idea_id}/score',
            headers=h,
            data={'criterion_id': criterion_id, 'value': 8},
            follow_redirects=False
        )
        assert response.status_code == 303

    response = client.post(
        f'/ideas/{idea_id}/review',
        headers=h,
        data={
            'recommendation': 'approve',
            'notes': 'Good pilot potential'
        },
        follow_redirects=False
    )
    assert response.status_code == 303

    with SessionLocal() as db:
        assert db.get(Idea, idea_id).status == 'review_complete'
        assert db.scalar(
            select(EvaluationReview).where(
                EvaluationReview.idea_id == idea_id
            )
        )

    login('adjudicator')
    assert client.get(
        f'/ideas/{idea_id}/assessment'
    ).status_code == 200

    assert client.post(
        f'/ideas/{idea_id}/status',
        headers=h,
        data={
            'new_status': 'awarded',
            'note': 'Too soon'
        }
    ).status_code == 409

    for decision in ('approved', 'awarded'):
        login('admin' if decision == 'approved' else 'adjudicator')
        response = client.post(
            f'/ideas/{idea_id}/status',
            headers=h,
            data={
                'new_status': decision,
                'note': 'Decision recorded for this innovation'
            },
            follow_redirects=False
        )
        assert response.status_code == 303

    login('applicant')
    for kind in ('approved', 'awarded'):
        cert = client.get(f'/ideas/{idea_id}/certificate/{kind}')
        assert cert.status_code == 200 and cert.content.startswith(b'%PDF')
    assert client.post(f'/ideas/{idea_id}/feedback',headers=h,data={'message':'Which branch should I visit?'}).status_code == 200
    assert 'Applicant Demo' in client.get(f'/ideas/{idea_id}/assessment').text
    assert 'Please validate seasonal irrigation demand.' in client.get(
        f'/ideas/{idea_id}/assessment'
    ).text
    assert client.get('/api/v1/ideas').json()[0]['status'] == 'awarded'
    assert client.get('/reports').status_code == 403


def test_numbers_must_be_valid_and_no_skips(sandbox):
    client, h, login = sandbox
    login('applicant')
    idea_id = new_draft(client, h)

    assert client.post(
        f'/journey/{idea_id}/1', headers=h, data=STEP1,
        follow_redirects=False
    ).status_code == 303

    assert client.post(
        f'/journey/{idea_id}/2', headers=h, data=STEP2,
        follow_redirects=False
    ).status_code == 303

    assert client.post(
        f'/journey/{idea_id}/3', headers=h, data=STEP3,
        follow_redirects=False
    ).status_code == 303

    for value in ('-1', 'NaN', 'Inf', '1000000000000'):
        payload = dict(STEP4, startup_cost=value)
        assert client.post(
            f'/journey/{idea_id}/4', headers=h, data=payload
        ).status_code == 422

    assert client.post(
        f'/journey/{idea_id}/4', headers=h, data=STEP4,
        follow_redirects=False
    ).status_code == 303

    assert client.post(
        f'/journey/{idea_id}/5',
        headers=h,
        data={'impact': 'Short', 'agree': 'yes'}
    ).status_code == 422

    assert client.post(
        f'/journey/{idea_id}/5',
        headers=h,
        data={'impact': STEP5['impact']}
    ).status_code == 422


def test_local_registration_and_local_password_recovery(sandbox, monkeypatch):
    """
    New applicants register and log in without email verification.
    Password recovery still uses the local development mail outbox.
    """
    from app import main as main_module
    from app import services

    sent_registration_emails = []

    def intercept_email(*args, **kwargs):
        sent_registration_emails.append((args, kwargs))
        return False

    with TestClient(
        app,
        base_url='http://127.0.0.1:8000',
        client=('127.0.0.1', 52111)
    ) as local:

        assert local.get('/register').status_code == 200

        headers = {
            'X-CSRF-Token': local.cookies['ceda_csrf']
        }

        email = 'new-signup@example.org'

        registration_data = {
            'first_name': 'New',
            'last_name': 'Applicant',
            'email': email,
            'phone': '',
            'password': PASSWORD,
            'confirm': PASSWORD,
            'agree': 'yes'
        }

        # An unavailable email provider must not block registration.
        monkeypatch.setattr(
            main_module, 'send_email', intercept_email
        )

        result = local.post(
            '/register',
            headers=headers,
            data=registration_data,
            follow_redirects=False
        )

        assert result.status_code == 303, result.text
        assert result.headers['location'] == '/login?registered=1'
        assert sent_registration_emails == []

        # Account must exist and allow immediate sign-in.
        with SessionLocal() as db:
            user = db.scalar(
                select(User).where(User.email == email)
            )
            assert user is not None
            assert user.role == 'submitter'
            assert user.is_active is True
            assert user.verified is True

        # Wrong password must not work.
        wrong_login = local.post(
            '/login',
            headers=headers,
            data={
                'email': email,
                'password': 'WrongPassword!123'
            },
            follow_redirects=False
        )
        assert wrong_login.status_code == 401

        # Correct password works without email verification.
        sign_in = local.post(
            '/login',
            headers=headers,
            data={
                'email': email,
                'password': PASSWORD
            },
            follow_redirects=False
        )
        assert sign_in.status_code == 303
        assert sign_in.headers['location'] == '/dashboard'

        assert local.get('/dashboard').status_code == 200
        assert local.get('/intake/new').status_code == 200

        # Restore sender before password-recovery test.
        monkeypatch.undo()

        # Log out and request password recovery.
        logout = local.post(
            '/logout',
            headers=headers,
            follow_redirects=False
        )
        assert logout.status_code == 303

        recovery = local.post(
            '/forgot',
            headers=headers,
            data={'email': email}
        )
        assert recovery.status_code == 200
        assert 'secure link to reset' in recovery.text

        outbox = (
            Path(services.__file__).resolve().parents[1]
            / 'instance'
            / 'mail_outbox'
        )

        reset_messages = sorted(
            (
                item for item in outbox.glob('*.txt')
                if email in item.read_text(encoding='utf-8')
                and 'password reset' in item.read_text(
                    encoding='utf-8'
                )
            ),
            key=lambda item: item.stat().st_mtime
        )

        assert reset_messages

        content = reset_messages[-1].read_text(
            encoding='utf-8'
        )
        match = re.search(
            r'/reset\?token=([^\s]+)',
            content
        )
        assert match is not None
        token = match.group(1)

        assert local.get(
            '/reset?token=' + token
        ).status_code == 200

        new_password = 'ChangedSecure2026!Omega'

        reset_result = local.post(
            '/reset',
            headers=headers,
            data={
                'token': token,
                'password': new_password,
                'confirm': new_password
            },
            follow_redirects=False
        )
        assert reset_result.status_code == 303

        # Old password is rejected after reset.
        old_login = local.post(
            '/login',
            headers=headers,
            data={
                'email': email,
                'password': PASSWORD
            },
            follow_redirects=False
        )
        assert old_login.status_code == 401

        # New password is accepted.
        new_login = local.post(
            '/login',
            headers=headers,
            data={
                'email': email,
                'password': new_password
            },
            follow_redirects=False
        )
        assert new_login.status_code == 303


def test_admin_document_publishing_and_permission_boundary(sandbox):
    client, h, login = sandbox
    login('applicant')

    assert client.get('/admin').status_code == 403
    assert client.post(
        '/admin/assets',
        headers=h,
        data={'title': 'Application requirements'},
        files={
            'file': (
                'app.pdf',
                b'%PDF-1.4\n%%EOF\n',
                'application/pdf'
            )
        }
    ).status_code == 403

    login('admin')
    assert client.get('/admin').status_code == 200

    result = client.post(
        '/admin/assets',
        headers=h,
        data={'title': 'Application requirements'},
        files={
            'file': (
                'app.pdf',
                b'not a valid pdf',
                'application/pdf'
            )
        }
    )
    assert result.status_code == 415

    result = client.post(
        '/admin/assets',
        headers=h,
        data={'title': 'Application requirements'},
        files={
            'file': (
                'app.pdf',
                b'%PDF-1.4\n%%EOF\n',
                'application/pdf'
            )
        },
        follow_redirects=False
    )
    assert result.status_code == 303

    from app.models import PortalAsset

    with SessionLocal() as db:
        asset = db.scalar(select(PortalAsset))
        assert asset is not None
        asset_id = asset.id

    login('applicant')
    assert client.get('/faq').status_code == 200

    response = client.get(f'/resources/{asset_id}')
    assert response.status_code == 200
    assert response.content.startswith(b'%PDF-')


def test_header_csp_and_role_api_scoping(sandbox):
    client, h, login = sandbox

    response = client.get('/')
    assert 'Content-Security-Policy' in response.headers
    assert 'object-src' in response.headers['Content-Security-Policy']
    assert client.get('/health').json() == {'status': 'ok'}

    for name, expected in [
        ('applicant', 'submitter'),
        ('evaluator', 'evaluator'),
        ('adjudicator', 'adjudicator'),
        ('admin', 'admin'),
        ('agent', 'agent')
    ]:
        login(name)
        assert client.get('/api/v1/me').json()['role'] == expected
        assert client.post(
            '/logout', follow_redirects=False
        ).status_code == 403
        assert client.get('/dashboard').status_code == 200


def test_two_evaluators_must_sign_off_before_adjudication(sandbox):
    client, h, login = sandbox

    with SessionLocal() as db:
        second = User(
            first_name='Second',
            last_name='Evaluator',
            email='eval2@example.org',
            role='evaluator',
            verified=True,
            password_hash=hash_password(PASSWORD)
        )
        db.add(second)
        db.commit()
        second_id = second.id

        first_id = db.scalar(
            select(User.id).where(
                User.email == 'evaluator@example.org'
            )
        )
        criterion_ids = list(db.scalars(select(Criterion.id)))

    login('applicant')
    idea_id = new_draft(client, h)
    submit(client, h, idea_id)
    login('admin')

    for evaluator_id in (first_id, second_id):
        assert client.post(
            f'/ideas/{idea_id}/assign',
            headers=h,
            data={'evaluator_id': evaluator_id},
            follow_redirects=False
        ).status_code == 303

    login('evaluator')
    for criterion_id in criterion_ids:
        assert client.post(
            f'/ideas/{idea_id}/score',
            headers=h,
            data={'criterion_id': criterion_id, 'value': 7},
            follow_redirects=False
        ).status_code == 303

    assert client.post(
        f'/ideas/{idea_id}/review',
        headers=h,
        data={
            'recommendation': 'approve',
            'notes': 'Good first review'
        },
        follow_redirects=False
    ).status_code == 303

    with SessionLocal() as db:
        assert db.get(Idea, idea_id).status == 'under_review'

    login('adjudicator')
    assert client.get(f'/ideas/{idea_id}').status_code == 404
    assert client.post(
        f'/ideas/{idea_id}/status',
        headers=h,
        data={
            'new_status': 'approved',
            'note': 'Too early'
        }
    ).status_code == 404

    login('eval2')
    for criterion_id in criterion_ids:
        assert client.post(
            f'/ideas/{idea_id}/score',
            headers=h,
            data={'criterion_id': criterion_id, 'value': 8},
            follow_redirects=False
        ).status_code == 303

    assert client.post(
        f'/ideas/{idea_id}/review',
        headers=h,
        data={
            'recommendation': 'approve',
            'notes': 'Second review complete'
        },
        follow_redirects=False
    ).status_code == 303

    with SessionLocal() as db:
        assert db.get(Idea, idea_id).status == 'review_complete'
        assert len(list(db.scalars(
            select(EvaluationReview).where(
                EvaluationReview.idea_id == idea_id
            )
        ))) == 2

    login('adjudicator')
    assert client.post(
        f'/ideas/{idea_id}/status',
        headers=h,
        data={
            'new_status': 'approved',
            'note': 'Evaluations confirmed'
        },
        follow_redirects=False
    ).status_code == 303


def test_stale_csrf_cookie_rotates_on_get_and_post_stays_protected(sandbox):
    client, headers, _ = sandbox

    client.cookies.set(
        'ceda_csrf',
        'stale.invalid',
        domain='testserver.local',
        path='/'
    )

    assert client.post(
        '/login',
        data={
            'email': 'admin@example.org',
            'password': PASSWORD
        },
        headers={'X-CSRF-Token': 'stale.invalid'}
    ).status_code == 403

    response = client.get('/login')
    assert response.status_code == 200

    fresh = client.cookies['ceda_csrf']
    assert fresh != 'stale.invalid'

    assert client.post(
        '/login',
        data={
            'email': 'admin@example.org',
            'password': PASSWORD
        },
        headers={'X-CSRF-Token': fresh},
        follow_redirects=False
    ).status_code == 303


def test_v2_admin_consultant_dispatch_and_private_task_updates(sandbox):
    client, h, login = sandbox
    from app.models import AgentTask, ChatRoom

    with SessionLocal() as db:
        agent_id = db.scalar(
            select(User.id).where(
                User.email == 'agent@example.org'
            )
        )
        applicant_id = db.scalar(
            select(User.id).where(
                User.email == 'applicant@example.org'
            )
        )
        room = ChatRoom(user_id=applicant_id)
        db.add(room)
        db.commit()
        room_id = room.id

    login('applicant')
    assert client.post(
        '/admin/agents/dispatch',
        headers=h,
        data={
            'agent_id': agent_id,
            'subject': 'Contact applicant',
            'instructions': 'Please follow up about the submitted documents.'
        }
    ).status_code == 403

    login('admin')
    page = client.get('/admin')
    assert page.status_code == 200
    assert 'Support agent assignments' in page.text
    assert 'Help centre content' in page.text
    assert 'Help &amp; FAQs' not in page.text

    assert client.post(
        '/admin/agents/dispatch',
        headers=h,
        data={
            'agent_id': agent_id,
            'subject': 'No',
            'instructions': 'Too short'
        }
    ).status_code == 422

    response = client.post(
        '/admin/agents/dispatch',
        headers=h,
        data={
            'agent_id': agent_id,
            'subject': 'Contact applicant',
            'instructions': 'Please follow up about the submitted documents.'
        },
        follow_redirects=False
    )
    assert response.status_code == 303

    assert client.post(
        f'/chat/{room_id}/assign',
        headers=h,
        data={'agent_id': agent_id},
        follow_redirects=False
    ).status_code == 303

    with SessionLocal() as db:
        task = db.scalar(select(AgentTask))
        assert task is not None
        assert task.state == 'assigned'
        task_id = task.id
        assert db.get(ChatRoom, room_id).agent_id == agent_id

    login('agent')
    assert 'Contact applicant' in client.get('/dashboard').text
    assert 'Help &amp; FAQs' not in client.get('/dashboard').text

    assert client.post(
        f'/agent/tasks/{task_id}/status',
        headers=h,
        data={'state': 'completed'}
    ).status_code == 409

    assert client.post(
        f'/agent/tasks/{task_id}/status',
        headers=h,
        data={'state': 'acknowledged'},
        follow_redirects=False
    ).status_code == 303

    assert client.post(
        f'/agent/tasks/{task_id}/status',
        headers=h,
        data={'state': 'completed'},
        follow_redirects=False
    ).status_code == 303

    with SessionLocal() as db:
        assert db.get(AgentTask, task_id).state == 'completed'

    login('evaluator')
    assert client.post(
        f'/agent/tasks/{task_id}/status',
        headers=h,
        data={'state': 'acknowledged'}
    ).status_code == 403

    login('admin')
    assert 'Completed' in client.get('/admin').text
    assert client.post(
        '/admin/content',
        headers=h,
        data={
            'kind': 'faq',
            'title': 'X',
            'body': 'Y'
        }
    ).status_code == 404


def test_v2_idle_timeout_is_server_enforced_and_polls_do_not_extend(sandbox):
    from datetime import timedelta
    from app.models import Session as AuthSession, now as clock

    client, h, login = sandbox
    login('applicant')

    with SessionLocal() as db:
        rec = db.scalar(
            select(AuthSession).order_by(AuthSession.id.desc())
        )
        assert rec.expires_at <= clock() + timedelta(minutes=30)
        rec.expires_at = clock() + timedelta(minutes=5)
        db.commit()
        session_id = rec.id

    assert client.get('/api/v1/notifications').status_code == 200

    with SessionLocal() as db:
        assert db.get(
            AuthSession, session_id
        ).expires_at < clock() + timedelta(minutes=6)

    assert client.post(
        '/api/v1/session/touch',
        headers=h
    ).status_code == 200

    with SessionLocal() as db:
        assert db.get(
            AuthSession, session_id
        ).expires_at > clock() + timedelta(minutes=29)

        rec = db.get(AuthSession, session_id)
        rec.expires_at = clock() - timedelta(seconds=2)
        db.commit()

    response = client.get('/dashboard')
    assert response.status_code == 401
    assert 'ceda_session=' in response.headers.get(
        'set-cookie', ''
    )
    assert '30 minutes of inactivity' in client.get(
        '/login?expired=1'
    ).text


def test_v2_timezone_fallback_and_no_faq_in_staff_shell(sandbox, monkeypatch):
    from zoneinfo import ZoneInfoNotFoundError
    from app import services

    client, h, login = sandbox

    def missing_zone(_):
        raise ZoneInfoNotFoundError('test')

    monkeypatch.setattr(
        services, 'ZoneInfo', missing_zone
    )
    assert isinstance(
        services.consultant_hours(), bool
    )

    for name in (
        'admin', 'agent', 'evaluator', 'adjudicator'
    ):
        login(name)
        assert 'Help &amp; FAQs' not in client.get(
            '/dashboard'
        ).text

    login('applicant')
    assert 'Help &amp; FAQs' in client.get(
        '/dashboard'
    ).text
    assert client.get('/faq').status_code == 200


def test_v2_unexpected_server_failure_returns_support_reference(sandbox, monkeypatch):
    from app import main as module

    client, h, login = sandbox
    login('agent')

    def fail():
        raise RuntimeError(
            'deliberately injected test exception'
        )

    monkeypatch.setattr(
        module, 'consultant_hours', fail
    )

    with TestClient(
        app, raise_server_exceptions=False
    ) as diagnostic_client:
        diagnostic_client.cookies.set(
            'ceda_session',
            client.cookies['ceda_session']
        )

        response = diagnostic_client.get('/dashboard')
        assert response.status_code == 500
        assert 'reference' in response.json()
        assert 'deliberately injected test exception' not in response.text
        assert 'database' not in response.text.lower()


def test_staff_dashboards_follow_live_review_and_decision(sandbox):
    from datetime import timedelta

    from app.models import Assignment, StatusEvent, now

    client, headers, login = sandbox
    login('applicant')
    idea_id = new_draft(client, headers)
    submit(client, headers, idea_id)
    with SessionLocal() as db:
        evaluator = db.scalar(select(User).where(User.role == 'evaluator'))
        evaluator_id = evaluator.id
        second = User(first_name='Second', last_name='Evaluator', email='panel@example.org',
                      role='evaluator', verified=True, password_hash=hash_password(PASSWORD))
        db.add(second)
        db.flush()
        second_id = second.id
        criteria_ids = list(db.scalars(select(Criterion.id)))
        db.commit()

    login('admin')
    page = client.get('/dashboard?focus=assign')
    assert 'Innovation operations' in page.text and f'/ideas/{idea_id}#assignment' in page.text
    response = client.post(f'/ideas/{idea_id}/assign-team', headers=headers,
                           data={'evaluator_ids': [str(evaluator_id), str(second_id)]},
                           follow_redirects=False)
    assert response.status_code == 303
    with SessionLocal() as db:
        review_start = now() - timedelta(days=11)
        for assignment in db.scalars(select(Assignment).where(Assignment.idea_id == idea_id)):
            assignment.created_at = review_start
        event = db.scalar(select(StatusEvent).where(StatusEvent.idea_id == idea_id,
                                                    StatusEvent.to_status == 'under_review'))
        event.created_at = review_start
        db.commit()

    response = client.post(f'/ideas/{idea_id}/remind-evaluators', headers=headers)
    assert response.status_code == 200
    assert 'Reminder sent to the pending evaluators.' in response.text
    repeated = client.post(f'/ideas/{idea_id}/remind-evaluators', headers=headers)
    assert 'A reminder was already sent' in repeated.text
    with SessionLocal() as db:
        recipients = set(db.scalars(select(Notification.user_id).where(
            Notification.text.like('Evaluation reminder:%'))))
    assert recipients == {evaluator_id, second_id}

    login('evaluator')
    page = client.get('/dashboard?review=Overdue')
    assert page.status_code == 200 and f'/ideas/{idea_id}#evaluate' in page.text
    assert client.get('/dashboard/scores.csv').status_code == 403
    assert client.post(f'/ideas/{idea_id}/remind-evaluators', headers=headers).status_code == 403
    scorecard = dict(recommendation='approve', notes='Evidence supports a workable pilot proposal.',
                     confirm='yes', **{f'score_{id}': '8' for id in criteria_ids})
    response = client.post(f'/ideas/{idea_id}/scorecard', headers=headers,
                           data=scorecard, follow_redirects=False)
    assert response.status_code == 303

    login('adjudicator')
    assert 'No cases are ready for adjudication.' in client.get('/dashboard').text
    assert STEP1['title'] not in client.get('/dashboard/scores.csv').text

    login('panel')
    scorecard.update(recommendation='reject', **{f'score_{id}': '5' for id in criteria_ids})
    assert client.post(f'/ideas/{idea_id}/scorecard', headers=headers,
                       data=scorecard, follow_redirects=False).status_code == 303
    page = client.get('/dashboard').text
    assert '2 of 2 complete' in page and 'My scoring vs panel average' in page

    login('adjudicator')
    comparison = client.get('/dashboard').text
    assert '3.25' in comparison and '1.50 / 5 spread' in comparison
    assert 'Impact vs feasibility' in comparison and 'data-plot-x' in comparison
    export = client.get('/dashboard/scores.csv')
    assert export.status_code == 200 and STEP1['title'] in export.text and '6.5,Yes' in export.text
    response = client.post(f'/ideas/{idea_id}/status', headers=headers,
                           data={'new_status': 'approved'}, follow_redirects=False)
    assert response.status_code == 303
    page = client.get('/dashboard').text
    assert 'Record award' in page and 'No cases are ready for adjudication.' in page


def test_super_admin_oversight_and_operations(sandbox):
    client, _, login = sandbox
    login('admin')
    assert 'System control centre' not in client.get('/dashboard').text
    with SessionLocal() as db:
        admin = db.scalar(select(User).where(User.role == 'admin'))
        admin.is_super_admin = True
        db.commit()
    assert 'System control centre' in client.get('/dashboard').text
    assert 'System control centre' in client.get('/dashboard?view=operations').text
    assert 'System control centre' in client.get('/dashboard?focus=assign').text
    assert client.get('/reports').status_code == 403
    assert client.get('/admin?account_role=evaluator').status_code == 200
