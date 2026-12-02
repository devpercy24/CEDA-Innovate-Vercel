from test_complete_workflow import sandbox, new_draft, STEP1, STEP2, STEP3, STEP4, STEP5
from app.database import SessionLocal
from app.models import Attachment, Idea
from sqlalchemy import select

def test_resume_draft_from_last_saved_stage_and_display_next_action(sandbox):
    client, headers, login = sandbox
    login('applicant')
    idea_id = new_draft(client, headers)
    for n, fields in enumerate([STEP1, STEP2, STEP3], start=1):
        r = client.post(f'/journey/{idea_id}/{n}', data=fields, headers=headers,
                        follow_redirects=False)
        assert r.status_code == 303, r.text
    page = client.get('/dashboard')
    assert page.status_code == 200
    assert f'/journey/{idea_id}/4' in page.text
    assert 'Idea 360 readiness' in page.text
    assert 'Continue Idea 360' in page.text


def test_supporting_pdf_upload_is_private_and_attached_to_submission(sandbox):
    client, headers, login = sandbox
    login('applicant')
    idea_id = new_draft(client, headers)
    for n, fields in enumerate([STEP1, STEP2, STEP3, STEP4], start=1):
        r = client.post(f'/journey/{idea_id}/{n}', data=fields, headers=headers,
                        follow_redirects=False)
        assert r.status_code == 303, r.text
    assert 'supporting_document' in client.get(f'/journey/{idea_id}/5').text
    response = client.post(f'/journey/{idea_id}/5', headers=headers, data=STEP5,
                           files={'supporting_document': ('evidence.pdf', b'%PDF-1.4\n% test evidence', 'application/pdf')},
                           follow_redirects=False)
    assert response.status_code == 303, response.text
    with SessionLocal() as db:
        uploaded = db.scalar(select(Attachment).where(Attachment.idea_id == idea_id))
        assert uploaded and uploaded.filename == 'evidence.pdf'
        assert db.get(Idea, idea_id).status == 'submitted'
        attachment_id = uploaded.id
    download = client.get(f'/attachments/{attachment_id}')
    assert download.status_code == 200
    assert download.content.startswith(b'%PDF-1.4')
    login('other')
    assert client.get(f'/attachments/{attachment_id}').status_code == 404


