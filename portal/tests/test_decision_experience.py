"""Regression coverage for the CEDA Agents directory and decision UI."""
from sqlalchemy import select
from test_complete_workflow import sandbox, new_draft, submit, STEP1
from app.database import SessionLocal
from app.models import User, Criterion
from app.security import hash_password


def test_super_admin_agents_directory_has_real_accounts_and_permissions(sandbox):
    client, headers, login = sandbox
    login('admin')
    assert client.get('/admin/agents').status_code == 403
    with SessionLocal() as db:
        admin = db.scalar(select(User).where(User.email == 'admin@example.org'))
        admin.is_super_admin = True
        db.commit()
    dashboard = client.get('/dashboard')
    assert dashboard.status_code == 200
    assert '/admin/agents' in dashboard.text
    directory = client.get('/admin/agents')
    assert directory.status_code == 200
    assert 'Agent Demo' in directory.text
    assert 'agent@example.org' in directory.text
    assert '/admin?account_role=agent' in directory.text
    login('agent')
    assert client.get('/admin/agents').status_code == 403


def test_review_confirmation_is_bound_to_saved_review_and_decision(sandbox):
    client, headers, login = sandbox
    login('applicant')
    idea_id = new_draft(client, headers)
    submit(client, headers, idea_id)
    login('admin')
    with SessionLocal() as db:
        evaluator_id = db.scalar(select(User.id).where(User.role == 'evaluator'))
        criterion_ids = list(db.scalars(select(Criterion.id)))
    assert client.post(f'/ideas/{idea_id}/assign', headers=headers,
                       data={'evaluator_id': evaluator_id}, follow_redirects=False).status_code == 303
    login('evaluator')
    page = client.get(f'/ideas/{idea_id}')
    assert 'data-review-confirm="evaluation"' in page.text
    assert 'evaluation-result-dialog' not in page.text
    data = {f'score_{id}': '8' for id in criterion_ids}
    data.update(recommendation='approve', notes='Evidence supports the pilot and proposed delivery plan.', confirm='yes')
    result = client.post(f'/ideas/{idea_id}/scorecard', headers=headers,
                         data=data, follow_redirects=False)
    assert result.status_code == 303
    saved = client.get(result.headers['location'])
    assert saved.status_code == 200
    assert 'evaluation-result-dialog' in saved.text
    assert '8.00 / 10' in saved.text
    login('adjudicator')
    page = client.get(f'/ideas/{idea_id}')
    assert 'data-review-confirm="decision"' in page.text
    assert 'decision-result-dialog' not in page.text
    result = client.post(f'/ideas/{idea_id}/status', headers=headers,
                         data={'new_status': 'approved', 'note': 'The evidence meets the evaluation criteria.'},
                         follow_redirects=False)
    assert result.status_code == 303
    assert '?decision=approved' in result.headers['location']
    saved = client.get(result.headers['location'])
    assert saved.status_code == 200
    assert 'decision-result-dialog' in saved.text
    assert 'The evidence meets the evaluation criteria.' in saved.text
    assert 'Application approved' in saved.text
    assert 'decision-result-dialog' not in client.get(f'/ideas/{idea_id}').text
