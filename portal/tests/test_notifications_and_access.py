"""Unread-state persistence and graphical super-admin governance.

These tests run with the isolated SQLite fixture; no MySQL credentials are used.
"""
from sqlalchemy import select
from test_complete_workflow import sandbox, PASSWORD
from app.database import SessionLocal
from app.models import User, Notification, Audit
from app.security import hash_password


def test_read_notifications_stay_read_across_sign_ins(sandbox):
    client,headers,login=sandbox
    with SessionLocal() as db:
        applicant=db.scalar(select(User).where(User.email=='applicant@example.org'))
        other=db.scalar(select(User).where(User.email=='other@example.org'))
        n1=Notification(user_id=applicant.id,text='Your idea has received feedback',link='/dashboard')
        n2=Notification(user_id=applicant.id,text='Your evaluator submitted a review',link='/notifications')
        private=Notification(user_id=other.id,text='Private notification',link='/dashboard')
        db.add_all([n1,n2,private]);db.commit()
        first,second,foreign=n1.id,n2.id,private.id
    login('applicant')
    assert client.get('/api/v1/notifications/unread-count').json()=={'unread':2}
    inbox=client.get('/notifications')
    assert inbox.status_code==200 and '2 unread' in inbox.text
    assert 'notification-entry is-unread' in inbox.text
    # Merely visiting the inbox never marks a notification as read.
    assert client.get('/api/v1/notifications/unread-count').json()['unread']==2
    # Opening an update both marks read and follows its trusted in-app destination.
    r=client.post(f'/notifications/{first}/open',headers=headers,follow_redirects=False)
    assert r.status_code==303 and r.headers['location']=='/dashboard'
    assert client.get('/api/v1/notifications/unread-count').json()['unread']==1
    assert client.post(f'/notifications/{foreign}/read',headers=headers).status_code==404
    # Read state is stored in the database, not in a cookie or the browser session.
    login('applicant')
    assert client.get('/api/v1/notifications/unread-count').json()['unread']==1
    assert client.get('/api/v1/notifications').json()[1]['read'] is True
    assert client.post('/notifications/read-all',headers=headers,follow_redirects=False).status_code==303
    login('applicant')
    assert client.get('/api/v1/notifications/unread-count').json()['unread']==0
    page=client.get('/notifications').text
    assert 'Mark all as read' not in page
    assert 'notification-entry is-read' in page
    login('other')
    assert client.get('/api/v1/notifications/unread-count').json()['unread']==1
    assert client.post(f'/notifications/{second}/open',headers=headers).status_code==404


def test_notification_link_cannot_redirect_outside_the_portal(sandbox):
    client,headers,login=sandbox
    with SessionLocal() as db:
        user=db.scalar(select(User).where(User.email=='applicant@example.org'))
        alert=Notification(user_id=user.id,text='Test internal link',link='https://example.com/redirect')
        db.add(alert);db.commit();alert_id=alert.id
    login('applicant')
    r=client.post(f'/notifications/{alert_id}/open',headers=headers,follow_redirects=False)
    assert r.status_code==303 and r.headers['location']=='/dashboard'
    assert client.get('/api/v1/notifications/unread-count').json()['unread']==0


def test_super_admin_role_cards_confirmation_and_audit_reason(sandbox):
    client,headers,login=sandbox
    with SessionLocal() as db:
        super_user=User(first_name='Portal',last_name='Owner',email='super-portal@example.org',
                        role='admin',verified=True,is_super_admin=True,password_hash=hash_password(PASSWORD))
        db.add(super_user);db.commit()
        applicant=db.scalar(select(User).where(User.email=='applicant@example.org'))
        applicant_id=applicant.id
    login('admin')
    page=client.get('/admin').text
    assert 'role-change-form' not in page  # ordinary administrators cannot assign roles
    # The fixture can only sign in seeded aliases; log in directly as our super admin.
    client.post('/logout',headers=headers,follow_redirects=False)
    r=client.post('/login',headers=headers,data={'email':'super-portal@example.org','password':PASSWORD},follow_redirects=False)
    assert r.status_code==303
    page=client.get('/admin').text
    for marker in ('role-option-card','role-confirm-dialog','confirm-role-change','selected-account-email','role-change-preview'):
        assert marker in page
    assert 'Choose their responsibility' in page and 'Confirm &amp; save role' in page
    r=client.post(f'/admin/users/{applicant_id}/role',headers=headers,
                  data={'role':'evaluator','reason':'Assigned to the evaluation committee'},follow_redirects=False)
    assert r.status_code==303
    with SessionLocal() as db:
        target=db.get(User,applicant_id)
        assert target.role=='evaluator'
        change=db.scalar(select(Audit).where(Audit.action=='user.role',Audit.entity_id==applicant_id))
        assert change is not None and 'Assigned to the evaluation committee' in change.details
        audit_id=change.id
    # Selecting an unchanged role should neither invalidate sessions nor add another audit entry.
    again=client.post(f'/admin/users/{applicant_id}/role',headers=headers,data={'role':'evaluator'},follow_redirects=False)
    assert again.status_code==303
    with SessionLocal() as db:
        assert db.scalar(select(Audit).where(Audit.action=='user.role',Audit.entity_id==applicant_id).order_by(Audit.id.desc())).id==audit_id
