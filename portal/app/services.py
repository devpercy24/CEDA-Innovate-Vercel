"""Shared notifications, mail delivery, and guarded idea-status transitions."""
import os
import secrets
import smtplib
import ssl
from pathlib import Path
from datetime import datetime, timezone, timedelta
from email.message import EmailMessage
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from .models import Notification, Preference, User, StatusEvent

STAGES=('draft','submitted','under_review','feedback_requested','resubmitted',
        'review_complete','approved','awarded','rejected')
ALLOWED={
    'draft': {'submitted'},
    'submitted': {'under_review'},
    'under_review': {'feedback_requested','review_complete'},
    'feedback_requested': {'resubmitted'},
    'resubmitted': {'under_review'},
    'review_complete': {'approved','rejected'},
    'approved': {'awarded'},
    'awarded': set(), 'rejected': set(),
}

def send_email(to,subject,body):
    host=os.getenv('SMTP_HOST','').strip()
    if not host:
        # Fully private LOCAL demonstration outbox. No pretend public delivery.
        if os.getenv('APP_ENV','production')=='local':
            try:
                folder=Path(__file__).resolve().parents[1]/'instance'/'mail_outbox'
                folder.mkdir(parents=True,exist_ok=True)
                name=secrets.token_hex(12)+'.txt'
                file=folder/name
                file.write_text(f'To: {to}\nSubject: {subject}\n\n{body}\n',encoding='utf-8')
                try:os.chmod(file,0o600)
                except OSError:pass
                return True
            except OSError:
                # A mail-outbox permissions error must never roll back a valid assignment.
                return False
        return False
    message=EmailMessage()
    message['To']=to
    message['From']=os.getenv('SMTP_FROM','no-reply@example.invalid')
    message['Subject']=subject
    message.set_content(body)
    try:
        port=int(os.getenv('SMTP_PORT','587'))
        secure=os.getenv('SMTP_SECURITY','starttls').lower()
        if secure=='ssl':
            connection=smtplib.SMTP_SSL(host,port,timeout=10,context=ssl.create_default_context())
        else:
            connection=smtplib.SMTP(host,port,timeout=10)
        with connection as smtp:
            if secure=='starttls':smtp.starttls(context=ssl.create_default_context())
            if os.getenv('SMTP_USERNAME'):
                smtp.login(os.getenv('SMTP_USERNAME'),os.getenv('SMTP_PASSWORD',''))
            smtp.send_message(message)
        return True
    except (OSError,smtplib.SMTPException,ValueError):return False

def notify(db,user_id,text,link='/dashboard'):
    db.add(Notification(user_id=user_id,text=text,link=link))
    user=db.get(User,user_id)
    preference=db.get(Preference,user_id)
    if user and user.verified and (preference is None or preference.email_updates):
        send_email(user.email,'CEDA Innovate — Update',text+'\n'+os.getenv('APP_BASE_URL','http://127.0.0.1:8000')+link)

def move_idea(db,idea,actor,new_status,note=''):
    if new_status not in ALLOWED.get(idea.status,set()):
        raise ValueError('Invalid workflow transition')
    old=idea.status;idea.status=new_status
    db.add(StatusEvent(idea_id=idea.id,actor_id=actor.id,from_status=old,to_status=new_status,note=note))
    notify(db,idea.owner_id,f'{idea.reference}: {new_status.replace("_"," ").title()}',f'/ideas/{idea.id}')

def consultant_hours():
    # Windows Python may not ship the IANA timezone database.  Use the named
    # timezone when available, with CAT (UTC+02:00) fallback for local demos.
    try:
        local_time = datetime.now(ZoneInfo('Africa/Gaborone'))
    except ZoneInfoNotFoundError:
        local_time = datetime.now(timezone(timedelta(hours=2)))
    return local_time.weekday() < 5 and 9 <= local_time.hour < 16
