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
from .production import base_url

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

def _api_email(to: str, subject: str, body: str, provider: str) -> bool:
    """Verified transactional email APIs. Keys never leave the server."""
    import httpx
    from_email = os.getenv('SMTP_FROM', '').strip()
    if not from_email or '@' not in from_email:
        return False
    if provider == 'brevo':
        key = os.getenv('BREVO_API_KEY', '').strip()
        if not key:
            return False
        sender_name = os.getenv('MAIL_SENDER_NAME', 'CEDA Innovate')
        url = 'https://api.brevo.com/v3/smtp/email'
        headers = {'api-key': key, 'accept': 'application/json'}
        data = {'sender': {'name': sender_name, 'email': from_email},
                'to': [{'email': to}], 'subject': subject, 'textContent': body}
    elif provider == 'resend':
        key = os.getenv('RESEND_API_KEY', '').strip()
        if not key:
            return False
        url = 'https://api.resend.com/emails'
        headers = {'Authorization': 'Bearer ' + key}
        data = {'from': from_email, 'to': [to], 'subject': subject, 'text': body}
    else:
        return False
    try:
        with httpx.Client(timeout=12.0) as client:
            response = client.post(url, headers=headers, json=data)
        return response.status_code in (200, 201, 202)
    except (httpx.HTTPError, ValueError):
        return False


def send_email(to, subject, body):
    """Deliver via Brevo/Resend API, SMTP, or a private LOCAL testing outbox.

    No fake successes in production; never write reset or verification tokens to logs.
    """
    provider = os.getenv('MAIL_PROVIDER', 'auto').strip().lower()
    if provider in ('brevo', 'resend'):
        return _api_email(to, subject, body, provider)
    host = os.getenv('SMTP_HOST', '').strip()
    if provider in ('auto', 'smtp') and host:
        message = EmailMessage()
        message['To'] = to
        message['From'] = os.getenv('SMTP_FROM', '')
        message['Subject'] = subject
        message.set_content(body)
        if '@' not in message['From']:
            return False
        try:
            port = int(os.getenv('SMTP_PORT', '587'))
            secure = os.getenv('SMTP_SECURITY', 'starttls').lower()
            if secure == 'ssl':
                connection = smtplib.SMTP_SSL(host, port, timeout=10, context=ssl.create_default_context())
            else:
                connection = smtplib.SMTP(host, port, timeout=10)
            with connection as smtp:
                if secure == 'starttls':
                    smtp.starttls(context=ssl.create_default_context())
                if os.getenv('SMTP_USERNAME'):
                    smtp.login(os.getenv('SMTP_USERNAME'), os.getenv('SMTP_PASSWORD', ''))
                smtp.send_message(message)
            return True
        except (OSError, smtplib.SMTPException, ValueError):
            return False
    if provider in ('auto', 'local') and os.getenv('APP_ENV', 'production') == 'local':
        try:
            folder = Path(__file__).resolve().parents[1] / 'instance' / 'mail_outbox'
            folder.mkdir(parents=True, exist_ok=True)
            file = folder / (secrets.token_hex(12) + '.txt')
            file.write_text(f'To: {to}\nSubject: {subject}\n\n{body}\n', encoding='utf-8')
            try: os.chmod(file, 0o600)
            except OSError: pass
            return True
        except OSError:
            return False
    return False

def notify(db,user_id,text,link='/dashboard'):
    db.add(Notification(user_id=user_id,text=text,link=link))
    user=db.get(User,user_id)
    preference=db.get(Preference,user_id)
    if user and user.verified and preference is not None and preference.email_updates:
        send_email(user.email,'CEDA Innovate — Update',text+'\n'+(base_url() or 'http://127.0.0.1:8000')+link)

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
