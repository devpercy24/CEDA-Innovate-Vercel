
import os, hashlib, hmac, secrets, re, csv, io, uuid, logging, zipfile, json
from pathlib import Path
from contextlib import asynccontextmanager
from datetime import timedelta
from . import configure
from .storage import ON_VERCEL, DATABASE_STORAGE, ROOT as UPLOAD_ROOT, MAX_DOCUMENT_BYTES, MAX_DOCUMENT_LABEL, save_file, serve_file, delete_file
from .production import base_url
from fastapi import FastAPI, Request, Form, UploadFile, File, HTTPException, Depends
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse, StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import select, func, delete, text, or_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session as DbSession
from .database import Base, engine, SessionLocal
from .models import User, Session, Idea, Attachment, Assignment, Criterion, Score, Feedback, StatusEvent, Notification, Preference, Audit, Content, ChatRoom, ChatMessage, ChatNotice, RateLimit, EvaluationReview, IdeaClassification, Idea360Profile, IdeaJourney, PortalAsset, Idea360Answer, Idea360Snapshot, AgentTask, AuthToken, now
from .security import hash_password, verify_password, validate_password, digest_token, create_token, consume_token, new_session, audit
from .services import notify, move_idea, send_email, consultant_hours, ALLOWED
from .idea360_adviser import advice_for
from .dashboard_data import applicant_dashboard
from .staff_dashboards import STAGES as STAFF_STAGES, admin_overview, evaluator_overview, adjudicator_overview, stage_start, status_events

ROOT = Path(__file__).resolve().parent
# Backward-compatible local path for installers and existing test helpers.
# Cloud deployments use app.storage and never write here.


@asynccontextmanager
async def lifespan(app):
    if not ON_VERCEL:
        Base.metadata.create_all(bind=engine)
    yield

app = FastAPI(
    title='CEDA Innovate',
    version='3.1.0',
    lifespan=lifespan,
    docs_url='/api/docs' if os.getenv('ENABLE_DOCS', 'false') == 'true' else None,
    redoc_url=None
)
app.mount('/static', StaticFiles(directory=ROOT / 'static'), name='static')
templates = Jinja2Templates(directory=ROOT / 'templates')
templates.env.globals['consultant_is_open'] = consultant_hours
templates.env.globals['max_document_label'] = MAX_DOCUMENT_LABEL

ROLE_NAMES = {
    'submitter': 'Applicant',
    'evaluator': 'Evaluator',
    'adjudicator': 'Adjudicator',
    'admin': 'Administrator',
    'agent': 'Support agent'
}
IDEA_AREAS = {
    'digital': 'Digital transformation',
    'services': 'Customer experience',
    'operations': 'Process improvement',
    'finance': 'Financial inclusion',
    'sustainability': 'Sustainability',
    'other': 'Other innovation'
}

def broadcast(db, role, text, link='/dashboard'):
    for recipient in db.scalars(select(User).where(User.role == role, User.is_active.is_(True), User.is_super_admin.is_(False))):
        notify(db, recipient.id, text, link)

def can_access_idea(db, user, idea):
    if user.role == 'submitter':
        return idea.owner_id == user.id
    if user.role == 'evaluator':
        # Evaluators may inspect any submitted idea, but scored reviews and
        # clarification requests are separately protected by assigned().
        return idea.status != 'draft' 
    if user.role == 'adjudicator':
        return idea.status in ('review_complete', 'approved', 'awarded', 'rejected')
    return user.role == 'admin' and idea.status != 'draft'

def assigned(db, idea_id, evaluator_id):
    return bool(db.scalar(select(Assignment.id).where(
        Assignment.idea_id == idea_id,
        Assignment.evaluator_id == evaluator_id
    )))

def active_criteria(db):
    return list(db.scalars(
        select(Criterion).where(Criterion.is_active.is_(True)).order_by(Criterion.id)
    ))

def review_score(db, idea_id, evaluator_id):
    criteria = active_criteria(db)
    if not criteria or abs(sum(c.weight for c in criteria) - 100) > 0.01:
        raise HTTPException(409, 'Evaluation weights must add up to 100%. Ask an administrator to correct the scorecard.')
    saved = list(db.scalars(select(Score).where(
        Score.idea_id == idea_id,
        Score.evaluator_id == evaluator_id
    )))
    by_criterion = {s.criterion_id: s.value for s in saved}
    if any(c.id not in by_criterion for c in criteria):
        raise HTTPException(409, 'Score every active criterion before submitting your review.')
    return round(sum(by_criterion[c.id] * c.weight / 100 for c in criteria), 2)

def all_reviews_complete(db, idea_id):
    evaluator_ids = list(db.scalars(
        select(Assignment.evaluator_id).where(Assignment.idea_id == idea_id)
    ))
    if not evaluator_ids:
        return False
    reviewers = set(db.scalars(
        select(EvaluationReview.evaluator_id).where(EvaluationReview.idea_id == idea_id)
    ))
    return all(x in reviewers for x in evaluator_ids)

def db_dep():
    with SessionLocal() as db:
        yield db

PASSIVE_ENDPOINTS = ('/api/v1/notifications', '/api/v1/chat/')
SESSION_IDLE_MINUTES = 30

def is_user_activity(request: Request) -> bool:
    path = request.url.path
    if request.method == 'GET' and path.startswith('/api/v1/notifications'):
        return False
    if path.startswith('/api/v1/chat/') and path.endswith('/messages'):
        return False
    return True

def current_user(request: Request, db: DbSession):
    token = request.cookies.get('ceda_session', '')
    if not token:
        return None
    session = db.scalar(select(Session).where(Session.token_hash == digest_token(token)))
    if not session or session.expires_at <= now():
        request.state.expired_session = True
        if session:
            db.delete(session)
            db.commit()
        return None
    user = db.get(User, session.user_id)
    if not user or not user.is_active:
        request.state.expired_session = True
        return None
    if not user.verified:
        return None
    if is_user_activity(request):
        session.expires_at = now() + timedelta(minutes=SESSION_IDLE_MINUTES)
        db.commit()
        request.state.refresh_session = True
    return user

def need_user(request, db, roles=None):
    u = current_user(request, db)
    if not u:
        raise HTTPException(401, 'Sign in required')
    if u.force_password_change and request.url.path not in ('/account/password', '/logout'):
        raise HTTPException(403, 'Password change required')
    path = request.url.path
    account_route = path.startswith(('/admin/users/', '/admin/applicants/'))
    if u.is_super_admin and not (path in ('/admin', '/admin/agents', '/admin/audit', '/admin/system', '/dashboard', '/logout', '/api/v1/me', '/api/v1/session/touch') or
            account_route or path.startswith(('/account/', '/notifications', '/api/v1/notifications'))):
        raise HTTPException(403, 'System administrators manage accounts and audits')
    if u.role == 'admin' and not u.is_super_admin and (path.startswith('/admin/users/') or path in ('/admin/applicants/invite','/admin/audit')):
        raise HTTPException(403, 'Account access requires a system administrator')
    if roles and u.role not in roles:
        raise HTTPException(403, 'Permission denied')
    return u

def signed_csrf():
    secret = os.getenv('APP_SECRET', '')
    if len(secret) < 32:
        raise RuntimeError('APP_SECRET must be configured. Run scripts/setup_local.py first.')
    nonce = secrets.token_urlsafe(32)
    signature = hmac.new(secret.encode(), nonce.encode(), hashlib.sha256).hexdigest()
    return nonce + '.' + signature

def valid_csrf_cookie(cookie: str) -> bool:
    try:
        nonce, signature = cookie.rsplit('.', 1)
        secret = os.environ['APP_SECRET']
        expected = hmac.new(secret.encode(), nonce.encode(), hashlib.sha256).hexdigest()
        return len(nonce) >= 40 and secrets.compare_digest(expected, signature)
    except (ValueError, KeyError):
        return False

def csrf(request):
    cookie = request.cookies.get('ceda_csrf', '')
    header = request.headers.get('x-csrf-token', '')
    if not valid_csrf_cookie(cookie) or not secrets.compare_digest(cookie, header):
        raise HTTPException(403, 'Invalid request token')

def render(request, name, **context):
    result = templates.TemplateResponse(request, name, context)
    if not valid_csrf_cookie(request.cookies.get('ceda_csrf', '')):
        result.set_cookie(
            'ceda_csrf', signed_csrf(), samesite='lax',
            secure=os.getenv('COOKIE_SECURE', 'false') == 'true',
            httponly=False
        )
    result.headers['Cache-Control'] = 'no-store'
    return result

def go(url):
    return RedirectResponse(url, status_code=303)

def rate(db, key, limit=6, minutes=15):
    rec = db.scalar(select(RateLimit).where(RateLimit.key == key[:120]))
    if not rec:
        rec = RateLimit(key=key[:120], count=0)
        db.add(rec)
        db.flush()
    if (now() - rec.window_start).total_seconds() > minutes * 60:
        rec.count = 0
        rec.window_start = now()
    rec.count += 1
    db.commit()
    if rec.count > limit:
        raise HTTPException(429, 'Too many attempts. Try again later.')

def client_addr(request):
    return request.client.host if request.client else 'unknown'

@app.middleware('http')
async def headers(request, call_next):
    if request.method == 'POST' and request.headers.get('content-type', '').startswith('multipart/form-data'):
        length = request.headers.get('content-length', '')
        if length.isdigit() and int(length) > 6 * 1024 * 1024:
            return JSONResponse(
                {'detail': 'Request exceeds the maximum upload size.'},
                status_code=413
            )
    response = await call_next(request)
    if getattr(request.state, 'expired_session', False):
        response.delete_cookie('ceda_session', path='/')
    elif getattr(request.state, 'refresh_session', False):
        response.set_cookie(
            'ceda_session',
            request.cookies['ceda_session'],
            httponly=True,
            samesite='lax',
            secure=os.getenv('COOKIE_SECURE', 'false') == 'true',
            max_age=SESSION_IDLE_MINUTES * 60,
            path='/'
        )
    if request.cookies.get('ceda_session') or getattr(request.state, 'refresh_session', False):
        response.headers['Cache-Control'] = 'no-store'
    for k, v in {
        'X-Content-Type-Options': 'nosniff',
        'X-Frame-Options': 'DENY',
        'Referrer-Policy': 'strict-origin-when-cross-origin',
        'Permissions-Policy': 'camera=(), microphone=(), geolocation=()',
        'Content-Security-Policy': "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
    }.items():
        response.headers[k] = v
    if os.getenv('APP_ENV') == 'production':
        response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
    return response

_error_log = logging.getLogger('ceda.errors')
if not _error_log.handlers:
    _error_log.setLevel(logging.ERROR)
    _log_dir = ROOT.parent / 'instance' / 'logs'
    try:
        if ON_VERCEL or os.getenv('APP_ENV') == 'production':
            raise OSError('Cloud logs must go to stderr')
        _log_dir.mkdir(parents=True, exist_ok=True)
        _error_log.addHandler(logging.FileHandler(_log_dir / 'errors.log', encoding='utf-8'))
    except OSError:
        _error_log.addHandler(logging.StreamHandler())

@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception):
    reference = secrets.token_hex(5).upper()
    _error_log.exception(
        '%s %s %s (%s)', reference, request.method,
        request.url.path, type(exc).__name__, exc_info=exc
    )
    return JSONResponse(
        {
            'detail': 'Something went wrong. Please try again or contact support with reference ' + reference,
            'reference': reference
        },
        status_code=500,
        headers={'Cache-Control': 'no-store'}
    )

@app.post('/api/v1/session/touch')
def session_touch(request: Request, db: DbSession = Depends(db_dep)):
    csrf(request)
    need_user(request, db)
    return {'ok': True, 'idle_timeout_seconds': SESSION_IDLE_MINUTES * 60}

@app.get('/', response_class=HTMLResponse)
def home(request: Request, db: DbSession = Depends(db_dep)):
    if current_user(request, db):
        return go('/dashboard')
    return render(request, 'landing.html')

@app.get('/register', response_class=HTMLResponse)
def register_page(request: Request):
    return render(request, 'register.html')

@app.post('/register')
def register(
    request: Request,
    first_name: str = Form(...),
    last_name: str = Form(...),
    email: str = Form(...),
    phone: str = Form(''),
    password: str = Form(...),
    confirm: str = Form(...),
    agree: str = Form(''),
    db: DbSession = Depends(db_dep)
):
    csrf(request)
    rate(db, 'register:' + client_addr(request), 10, 60)
    validate_password(password)

    if password != confirm:
        raise HTTPException(422, 'Passwords do not match')
    if agree != 'yes':
        raise HTTPException(422, 'Terms acceptance required')

    email = email.strip().lower()
    first_name = first_name.strip()
    last_name = last_name.strip()

    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email) or len(email) > 254:
        raise HTTPException(422, 'Invalid email address')

    if not (2 <= len(first_name) <= 100 and 2 <= len(last_name) <= 100):
        raise HTTPException(422, 'Enter a valid first and last name')

    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, 'Account already exists')

    user = User(
        first_name=first_name,
        last_name=last_name,
        email=email,
        phone=phone.strip()[:32],
        password_hash=hash_password(password),
        role='submitter',
        verified=True,
        is_active=True,
        force_password_change=False
    )

    db.add(user)
    try:
        db.flush()
        db.add(Preference(user_id=user.id))
        audit(db, user, 'account.register')
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Account already exists')

    return go('/login?registered=1')

# Legacy verification routes retained for existing unverified accounts.
@app.get('/verify')
def verify(request: Request, token: str, db: DbSession = Depends(db_dep)):
    user_id = consume_token(db, token, 'verify')
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, 'Account not found')
    user.verified = True
    audit(db, user, 'account.verify')
    db.commit()
    return go('/login?verified=1')

@app.get('/verify/resend', response_class=HTMLResponse)
def resend_verify_page(request: Request):
    return render(request, 'resend_verification.html')

@app.post('/verify/resend')
def resend_verify(request: Request, email: str = Form(...), db: DbSession = Depends(db_dep)):
    csrf(request)
    rate(db, 'verify-resend:' + client_addr(request), 5, 30)
    email = email.lower().strip()
    user = db.scalar(select(User).where(User.email == email))
    if user and user.is_active and not user.verified:
        token = create_token(db, user.id, 'verify', 1440)
        url = (
            (base_url() or 'http://127.0.0.1:8000').rstrip('/')
            + '/verify?token=' + token
        )
        if send_email(
            user.email,
            'Your CEDA Innovate verification link',
            'Please verify your email address:\n' + url
        ):
            audit(db, user, 'account.verify_resend', 'user', user.id)
            db.commit()
        else:
            db.rollback()
    return render(
        request,
        'message.html',
        title='Verification requested',
        message='If this account is awaiting verification, an activation link has been requested.'
    )

@app.get('/login', response_class=HTMLResponse)
def login_page(request: Request):
    return render(
        request,
        'login.html',
        expired=request.query_params.get('expired') == '1',
        verified=request.query_params.get('verified') == '1',
        check_email=False,
        registered=request.query_params.get('registered') == '1'
    )

# Restored missing POST login route.


def login_otp_enabled() -> bool:
    # Production defaults to verified email second factor, local demos can opt in.
    default = 'false'
    return os.getenv('LOGIN_OTP_ENABLED', default).strip().lower() == 'true'

@app.post('/login')
def login(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: DbSession = Depends(db_dep)
):
    csrf(request)
    email = email.strip().lower()

    rate(
        db,
        'login:' + client_addr(request) + ':' +
        hashlib.sha256(email.encode()).hexdigest()[:18],
        7,
        15
    )

    user = db.scalar(select(User).where(User.email == email))
    if not user or not verify_password(password, user.password_hash) or not user.is_active:
        raise HTTPException(401, 'Invalid email or password')
    if not user.verified:
        raise HTTPException(403, 'Account activation is required before signing in.')

    if login_otp_enabled():
        # OTPs are not stored in plaintext. An unguessable challenge cookie
        # binds the code to this browser and a short expiration window.
        challenge = secrets.token_urlsafe(32)
        code = f'{secrets.randbelow(1000000):06d}'
        db.add(AuthToken(user_id=user.id, purpose='login_otp',
                         token_hash=digest_token(challenge + ':' + code),
                         expires_at=now() + timedelta(minutes=10)))
        db.flush()
        message = ('Your CEDA Innovate sign-in verification code is ' + code +
                   '. It expires in 10 minutes. Never share this code. ' +
                   'If you did not request it, ignore this email.')
        if not send_email(user.email, 'CEDA Innovate - Sign-in verification', message):
            db.rollback()
            raise HTTPException(503, 'Sign-in verification email is unavailable. Please contact support.')
        audit(db, user, 'account.login_otp_sent')
        db.commit()
        response = go('/login/verify')
        response.set_cookie('ceda_pending_login', challenge, max_age=600, httponly=True,
                            samesite='lax', secure=os.getenv('COOKIE_SECURE','false') == 'true')
        return response

    token = new_session(db, user.id)
    audit(db, user, 'account.login')
    db.commit()

    response = go('/account/password' if user.force_password_change else '/dashboard')
    response.set_cookie(
        'ceda_session',
        token,
        httponly=True,
        samesite='lax',
        secure=os.getenv('COOKIE_SECURE', 'false') == 'true',
        max_age=SESSION_IDLE_MINUTES * 60
    )
    return response

@app.get('/login/verify', response_class=HTMLResponse)
def login_verify_page(request: Request):
    if not request.cookies.get('ceda_pending_login'):
        return go('/login')
    return render(request, 'login_otp.html', error=None)


@app.post('/login/verify')
def login_verify_post(request: Request, code: str = Form(...), db: DbSession = Depends(db_dep)):
    csrf(request)
    challenge = request.cookies.get('ceda_pending_login', '')
    rate(db, 'otp:' + client_addr(request), 6, 10)
    if not (len(challenge) >= 36 and re.fullmatch(r'[0-9]{6}', code)):
        raise HTTPException(401, 'Invalid or expired verification code')
    record = db.scalar(select(AuthToken).where(
        AuthToken.token_hash == digest_token(challenge + ':' + code),
        AuthToken.purpose == 'login_otp', AuthToken.used_at.is_(None),
        AuthToken.expires_at > now()))
    if record is None:
        raise HTTPException(401, 'Invalid or expired verification code')
    user = db.get(User, record.user_id)
    if user is None or not user.verified or not user.is_active:
        raise HTTPException(403, 'Account is not available')
    record.used_at = now()
    token = new_session(db, user.id)
    audit(db, user, 'account.login_verified')
    db.commit()
    response = go('/account/password' if user.force_password_change else '/dashboard')
    response.delete_cookie('ceda_pending_login')
    response.set_cookie('ceda_session', token, httponly=True,
                        samesite='lax', secure=os.getenv('COOKIE_SECURE','false') == 'true',
                        max_age=SESSION_IDLE_MINUTES*60)
    return response


@app.post('/logout')
def logout(request: Request, db: DbSession = Depends(db_dep)):
    csrf(request)
    token = request.cookies.get('ceda_session', '')
    if token:
        s = db.scalar(select(Session).where(Session.token_hash == digest_token(token)))
        if s:
            db.delete(s)
            db.commit()
    response = go('/login')
    response.delete_cookie('ceda_session')
    return response

@app.get('/forgot', response_class=HTMLResponse)
def forgot_page(request: Request):
    return render(request, 'forgot.html')

@app.post('/forgot')
def forgot(request: Request, email: str = Form(...), db: DbSession = Depends(db_dep)):
    csrf(request)
    rate(db, 'forgot:' + client_addr(request), 6, 30)
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if user and user.is_active and user.verified:
        token = create_token(db, user.id, 'reset', 30)
        delivered = send_email(
            user.email,
            'CEDA Innovate password reset',
            'Reset your password using this link (expires in 30 minutes):\n' +
            (base_url() or 'http://127.0.0.1:8000').rstrip('/') + '/reset?token=' + token
        )
        if delivered:
            audit(db, user, 'account.reset_requested', 'user', user.id)
            db.commit()
        else:
            db.rollback()
    return render(
        request,
        'message.html',
        title='Password recovery',
        message='If the email is registered, you will receive a secure link to reset your password.'
    )

@app.get('/reset', response_class=HTMLResponse)
def reset_page(request: Request, token: str):
    return render(request, 'reset.html', token=token)

@app.post('/reset')
def reset(
    request: Request,
    token: str = Form(...),
    password: str = Form(...),
    confirm: str = Form(...),
    db: DbSession = Depends(db_dep)
):
    csrf(request)
    validate_password(password)
    if password != confirm:
        raise HTTPException(422, 'Passwords do not match')
    u = db.get(User, consume_token(db, token, 'reset'))
    u.password_hash = hash_password(password)
    u.force_password_change = False
    for s in db.scalars(select(Session).where(Session.user_id == u.id)):
        db.delete(s)
    audit(db, u, 'account.reset')
    db.commit()
    return go('/login')

@app.get('/account/password', response_class=HTMLResponse)
def password_page(request: Request, db: DbSession = Depends(db_dep)):
    user = current_user(request, db)
    if not user:
        raise HTTPException(401)
    return render(request, 'password.html', user=user)

@app.post('/account/password')
def change_password(
    request: Request,
    current: str = Form(...),
    password: str = Form(...),
    confirm: str = Form(...),
    db: DbSession = Depends(db_dep)
):
    csrf(request)
    u = current_user(request, db)
    if not u:
        raise HTTPException(401)
    if not verify_password(current, u.password_hash):
        raise HTTPException(403, 'Current password incorrect')
    validate_password(password)
    if password != confirm:
        raise HTTPException(422, 'Passwords do not match')
    u.password_hash = hash_password(password)
    u.force_password_change = False
    current = digest_token(request.cookies.get('ceda_session', ''))
    for other in db.scalars(select(Session).where(
        Session.user_id == u.id,
        Session.token_hash != current
    )):
        db.delete(other)
    audit(db, u, 'account.password_change')
    db.commit()
    return go('/dashboard')

@app.get('/dashboard', response_class=HTMLResponse)
def dashboard(request: Request, db: DbSession = Depends(db_dep)):
    user = need_user(request, db)
    notifications = list(db.scalars(
        select(Notification).where(Notification.user_id == user.id)
        .order_by(Notification.id.desc()).limit(10)
    ))
    if user.role == 'submitter':
        ideas = list(db.scalars(
            select(Idea).where(Idea.owner_id == user.id)
            .order_by(Idea.created_at.desc())
        ))
        selected = request.query_params.get('idea', '')
        return render(
            request, 'dashboard.html', user=user, ideas=ideas,
            notifications=notifications, prefs=db.get(Preference, user.id),
            **applicant_dashboard(db, user, ideas, int(selected) if selected.isdigit() else None)
        )
    if user.role == 'evaluator':
        return render(request, 'evaluator_dashboard.html', user=user,
                      notifications=notifications, **evaluator_overview(db, user))
    if user.role == 'adjudicator':
        return render(request, 'adjudicator_dashboard.html', user=user,
                      **adjudicator_overview(db))
    if user.role == 'admin' and user.is_super_admin:
        roles = db.execute(select(User.role, func.count(User.id)).group_by(User.role).order_by(User.role)).all()
        disabled = db.scalar(select(func.count(User.id)).where(User.is_active.is_(False)))
        privileged = db.scalar(select(func.count(User.id)).where(User.role == 'admin', User.is_super_admin.is_(True)))
        changes = list(db.scalars(select(Audit).where(Audit.entity_type == 'user')
                                  .order_by(Audit.id.desc()).limit(8)))
        health = [('Database connection', 'Configured'),
                  ('Private file storage', 'Configured' if DATABASE_STORAGE or os.getenv('APP_ENV','local') == 'local' else 'Review'),
                  ('Sign-in email verification', 'Configured' if login_otp_enabled() else 'Review'),
                  ('Email transport', 'Configured' if os.getenv('MAIL_PROVIDER','auto').lower() in ('smtp','resend','brevo','local') else 'Review')]
        return render(request, 'super_admin_dashboard.html', user=user, roles=roles,
                      role_names=ROLE_NAMES, changes=changes, health=health,
                      metrics=[('Registered accounts', sum(n for _, n in roles), 'All portal roles'),
                               ('Super administrators', privileged, 'Accounts with elevated permissions'),
                               ('Disabled accounts', disabled, 'Sign-in disabled')])
    if user.role == 'admin':
        return render(request, 'admin_dashboard.html', user=user,
                      **admin_overview(db))
    if user.role == 'agent':
        rooms = list(db.scalars(
            select(ChatRoom).where(
                (ChatRoom.agent_id == user.id) | (ChatRoom.agent_id.is_(None))
            ).order_by(ChatRoom.created_at.desc()).limit(100)
        ))
        return render(
            request, 'agent_dashboard.html', user=user,
            rooms=rooms, notifications=notifications,
            open_now=consultant_hours(),
            tasks=list(db.scalars(
                select(AgentTask).where(AgentTask.agent_id == user.id)
                .order_by(AgentTask.id.desc()).limit(30)
            ))
        )
    raise HTTPException(403, 'Unknown account role')

@app.post('/ideas/{idea_id}/remind-evaluators')
def remind_evaluators(request: Request, idea_id: int, db: DbSession = Depends(db_dep)):
    csrf(request)
    admin_user = need_user(request, db, ('admin',))
    idea = db.scalar(select(Idea).where(Idea.id == idea_id).with_for_update())
    if not idea or idea.status != 'under_review':
        raise HTTPException(409, 'This application has no open evaluation')
    events = status_events(db, [idea.id])
    start = stage_start(idea, events)
    if now() < start + timedelta(days=STAFF_STAGES['under_review'][1]):
        raise HTTPException(409, 'Reminders are available once the evaluation is overdue')
    completed = select(EvaluationReview.id).where(
        EvaluationReview.idea_id == idea.id,
        EvaluationReview.evaluator_id == Assignment.evaluator_id
    ).exists()
    recipients = list(db.scalars(
        select(User.id).join(Assignment, Assignment.evaluator_id == User.id).where(
            Assignment.idea_id == idea.id, ~completed, User.role == 'evaluator',
            User.is_active.is_(True), User.verified.is_(True)
        )
    ))
    if not recipients:
        return go('/dashboard?focus=review&late=1&reminder=unavailable#queue')
    already_sent = db.scalar(select(Audit.id).where(
        Audit.action == 'evaluation.remind', Audit.entity_type == 'idea', Audit.entity_id == idea.id,
        Audit.created_at >= now() - timedelta(hours=24)
    ).limit(1))
    if already_sent:
        return go('/dashboard?focus=review&late=1&reminder=recent#queue')
    for recipient in recipients:
        notify(db, recipient, f'Evaluation reminder: {idea.reference} is overdue.', f'/ideas/{idea.id}#evaluate')
    audit(db, admin_user, 'evaluation.remind', 'idea', idea.id, str(len(recipients)))
    db.commit()
    return go('/dashboard?focus=review&late=1&reminder=sent#queue')


@app.get('/dashboard/scores.csv')
def export_dashboard_scores(request: Request, db: DbSession = Depends(db_dep)):
    user = need_user(request, db, ('adjudicator',))
    overview = adjudicator_overview(db)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Reference', 'Title', *(csv_cell(c.name) for c in overview['criteria']),
                     'Weighted score / 10', 'Panel disagreement'])
    for row in overview['rows']:
        writer.writerow([csv_cell(row['idea'].reference), csv_cell(row['idea'].title),
                         *(round(value, 2) if value is not None else '' for value in row['cells']),
                         round(row['total'], 2) if row['total'] is not None else '',
                         'Yes' if row['flagged'] else 'No'])
    audit(db, user, 'report.export_scores')
    db.commit()
    return StreamingResponse(iter([output.getvalue()]), media_type='text/csv',
                             headers={'Content-Disposition': 'attachment; filename="ceda_score_comparison.csv"'})


def csv_cell(value: str):
    if value.startswith(('\t', '\r', '\n')) or value.lstrip().startswith(('=', '+', '-', '@')):
        return "'" + value
    return value


@app.get('/ideas/library', response_class=HTMLResponse)
def idea_library(request: Request, q: str = '', state: str = 'all', page: int = 1,
                 db: DbSession = Depends(db_dep)):
    user = need_user(request, db, ('admin', 'evaluator'))
    if user.is_super_admin:
        raise HTTPException(403, 'Account administrators do not inspect proposals')
    statuses = ['submitted','under_review','feedback_requested','resubmitted',
                'review_complete','approved','rejected','awarded']
    if state not in statuses and state != 'all':
        raise HTTPException(422, 'Unknown status')
    query = select(Idea).where(Idea.status != 'draft')
    q = q.strip()[:100]
    if q:
        safe = '%' + q.replace('\\','\\\\').replace('%','\\%').replace('_','\\_') + '%'
        user_match = select(User.id).where(or_(User.first_name.ilike(safe, escape='\\'),
                                  User.last_name.ilike(safe, escape='\\'),
                                  User.email.ilike(safe, escape='\\')))
        query = query.where(or_(Idea.title.ilike(safe, escape='\\'),
                                Idea.reference.ilike(safe, escape='\\'),
                                Idea.owner_id.in_(user_match)))
    if state != 'all': query = query.where(Idea.status == state)
    page = max(1,min(100000, page)); size=30
    count=db.scalar(select(func.count()).select_from(query.subquery())) or 0
    ideas=list(db.scalars(query.order_by(Idea.id.desc()).offset((page-1)*size).limit(size)))
    return render(request,'idea_library.html',user=user,q=q,state=state,
                  statuses=statuses,total=count,page=page,ideas=ideas,more=page*size<count)


@app.get('/ideas/new')
def legacy_start_link():
    return go('/intake/new')

@app.get('/ideas/{idea_id}', response_class=HTMLResponse)
def idea_detail(request: Request, idea_id: int, db: DbSession = Depends(db_dep)):
    u = need_user(request, db)
    idea = db.get(Idea, idea_id)
    if not idea:
        raise HTTPException(404)
    if idea.status == 'draft' and u.role == 'submitter' and idea.owner_id == u.id:
        return go(f'/journey/{idea_id}/1')
    if not can_access_idea(db, u, idea):
        raise HTTPException(404, 'Submission not found')
    messages = list(db.scalars(
        select(Feedback).where(Feedback.idea_id == idea.id).order_by(Feedback.created_at)
    ))
    events = list(db.scalars(
        select(StatusEvent).where(StatusEvent.idea_id == idea.id).order_by(StatusEvent.created_at)
    ))
    criteria = list(db.scalars(
        select(Criterion).where(Criterion.is_active == True)
    )) if u.role == 'evaluator' else []
    scores = list(db.scalars(
        select(Score).where(Score.idea_id == idea.id, Score.evaluator_id == u.id)
    )) if u.role == 'evaluator' else []
    assignments = list(db.scalars(
        select(Assignment).where(Assignment.idea_id == idea.id)
    )) if u.role in ('admin', 'adjudicator') else []
    evaluators = list(db.scalars(
        select(User).where(User.role == 'evaluator', User.is_active.is_(True), User.verified.is_(True))
    )) if u.role == 'admin' else []
    reviews = list(db.scalars(
        select(EvaluationReview).where(EvaluationReview.idea_id == idea.id)
    )) if u.role in ('admin', 'adjudicator') else []
    my_review = db.scalar(
        select(EvaluationReview).where(
            EvaluationReview.idea_id == idea.id,
            EvaluationReview.evaluator_id == u.id
        )
    ) if u.role == 'evaluator' else None
    classification = db.get(IdeaClassification, idea.id)
    score_map = {x.criterion_id: x for x in scores}
    return render(
        request, 'idea_detail.html',
        user=u, idea=idea, messages=messages, events=events,
        feedback_authors={person.id: f'{person.first_name} {person.last_name}' for person in
                          db.scalars(select(User).where(User.id.in_({message.author_id for message in messages})))},
        criteria=criteria, scores=scores, score_map=score_map,
        assignments=assignments, evaluators=evaluators,
        allowed=ALLOWED.get(idea.status, set()),
        consultant_open=consultant_hours(), reviews=reviews,
        my_review=my_review, classification=classification,
        evaluator_is_assigned=(assigned(db, idea.id, u.id) if u.role=='evaluator' else False)
    )

@app.post('/ideas/{idea_id}/resubmit')
def resubmit(
    request: Request, idea_id: int,
    summary: str = Form(...), problem: str = Form(...),
    solution: str = Form(...), impact: str = Form(...),
    db: DbSession = Depends(db_dep)
):
    csrf(request)
    u = need_user(request, db, ('submitter',))
    idea = db.get(Idea, idea_id)
    if not idea or idea.owner_id != u.id:
        raise HTTPException(404)
    if idea.status != 'feedback_requested':
        raise HTTPException(409, 'Not awaiting resubmission')
    if any(len(x.strip()) < 15 for x in (summary, problem, solution, impact)):
        raise HTTPException(422, 'Descriptions too short')
    idea.summary = summary[:15000]
    idea.problem = problem[:15000]
    idea.solution = solution[:15000]
    idea.impact = impact[:15000]
    idea.version += 1
    answer_map = {}
    for row in db.scalars(select(Idea360Answer).where(Idea360Answer.idea_id == idea.id)):
        if row.question_key in ('problem', 'solution', 'impact'):
            row.answer = {
                'problem': idea.problem,
                'solution': idea.solution,
                'impact': idea.impact
            }[row.question_key]
        answer_map[row.question_key] = row.answer
    if all(k in answer_map for k in (
        'startup_cost', 'funding_available', 'monthly_revenue',
        'monthly_cost', 'customers', 'competitors', 'evidence',
        'location', 'project_months', 'main_risk'
    )):
        from .journey import summarize
        db.add(Idea360Snapshot(
            idea_id=idea.id, author_id=u.id,
            revision=idea.version, idea_version=idea.version,
            engine='evidence_rules',
            report_json=__import__('json').dumps({
                **summarize(answer_map),
                'adviser': advice_for(answer_map)
            })
        ))
    db.execute(delete(Score).where(Score.idea_id == idea.id))
    db.execute(delete(EvaluationReview).where(EvaluationReview.idea_id == idea.id))
    move_idea(db, idea, u, 'resubmitted')
    if db.scalar(select(Assignment.id).where(Assignment.idea_id == idea.id)):
        move_idea(db, idea, u, 'under_review', 'Updated version returned to assigned evaluators')
        for ev in db.scalars(select(Assignment).where(Assignment.idea_id == idea.id)):
            notify(db, ev.evaluator_id, f'{idea.reference} has been resubmitted for review.', f'/ideas/{idea.id}')
    else:
        broadcast(db, 'admin', f'{idea.reference} was resubmitted and needs assignment.', f'/ideas/{idea.id}')
    audit(db, u, 'idea.resubmit', 'idea', idea.id)
    db.commit()
    return go(f'/ideas/{idea.id}')

@app.post('/ideas/{idea_id}/feedback')
def feedback(request: Request, idea_id: int, message: str = Form(...), db: DbSession = Depends(db_dep)):
    csrf(request)
    u = need_user(request, db)
    idea = db.get(Idea, idea_id)
    if not idea:
        raise HTTPException(404)
    if u.role == 'submitter':
        if idea.owner_id != u.id or idea.status not in ('feedback_requested', 'resubmitted','review_complete','approved','awarded','rejected'):
            raise HTTPException(403)
    elif u.role == 'evaluator':
        if idea.status != 'under_review' or not assigned(db, idea_id, u.id):
            raise HTTPException(403)
        if db.scalar(select(EvaluationReview.id).where(
            EvaluationReview.idea_id == idea_id,
            EvaluationReview.evaluator_id == u.id
        )):
            raise HTTPException(409, 'Review was already submitted')
    elif u.role != 'admin' or idea.status not in ('review_complete','approved','awarded','rejected'):
        raise HTTPException(403)
    if not 2 <= len(message.strip()) <= 5000:
        raise HTTPException(422)
    db.add(Feedback(idea_id=idea_id, author_id=u.id, message=message.strip()))
    if u.id != idea.owner_id:
        notify(db, idea.owner_id, 'New feedback on ' + idea.reference, f'/ideas/{idea.id}')
    elif idea.status in ('review_complete','approved','awarded','rejected'):
        broadcast(db, 'admin', 'Applicant follow-up on ' + idea.reference, f'/ideas/{idea.id}')
    audit(db, u, 'idea.feedback', 'idea', idea_id)
    db.commit()
    return go(f'/ideas/{idea.id}')

@app.post('/ideas/{idea_id}/status')
def status(
    request: Request, idea_id: int,
    new_status: str = Form(...), note: str = Form(''),
    db: DbSession = Depends(db_dep)
):
    csrf(request)
    u = need_user(request, db, ('admin', 'adjudicator'))
    if u.role == 'admin' and new_status != 'approved':
        raise HTTPException(403, 'Only adjudicators record awards and rejections')
    idea = db.scalar(select(Idea).where(Idea.id == idea_id).with_for_update())
    if not idea or not can_access_idea(db, u, idea):
        raise HTTPException(404)
    transitions = {
        'review_complete': ('approved', 'rejected'),
        'approved': ('awarded',)
    }
    if new_status not in transitions.get(idea.status, ()):
        raise HTTPException(409, 'This decision is not permitted at the current stage')
    if idea.status == 'review_complete' and not all_reviews_complete(db, idea_id):
        raise HTTPException(409, 'All assigned evaluators must complete their reviews')
    if new_status in ('rejected', 'awarded') and not note.strip():
        raise HTTPException(422, 'A decision note is required')
    try:
        move_idea(db, idea, u, new_status, note[:1000])
    except ValueError:
        raise HTTPException(409, 'Invalid workflow transition')
    if new_status == 'approved':
        broadcast(db, 'admin', f'{idea.reference} has been approved.', f'/ideas/{idea.id}')
    audit(db, u, 'idea.decision', 'idea', idea_id, new_status)
    db.commit()
    return go(f'/ideas/{idea.id}?decision={new_status}')

@app.post('/ideas/{idea_id}/assign')
def assign(request: Request, idea_id: int, evaluator_id: int = Form(...), db: DbSession = Depends(db_dep)):
    csrf(request)
    u = need_user(request, db, ('admin',))
    idea = db.get(Idea, idea_id)
    evaluator = db.get(User, evaluator_id)
    if not idea or not evaluator or evaluator.role != 'evaluator' or not evaluator.is_active or not evaluator.verified:
        raise HTTPException(422, 'Choose a verified, active evaluator')
    if idea.status not in ('submitted', 'under_review', 'resubmitted'):
        raise HTTPException(409, 'The review team can only be changed during an active review')
    if assigned(db, idea_id, evaluator_id):
        raise HTTPException(409, 'Evaluator already assigned')
    db.add(Assignment(idea_id=idea_id, evaluator_id=evaluator_id))
    if idea.status in ('submitted', 'resubmitted'):
        move_idea(db, idea, u, 'under_review', 'Evaluator assigned')
    notify(db, evaluator_id, f'You have been assigned idea {idea.reference}.', f'/ideas/{idea_id}')
    audit(db, u, 'evaluation.assign', 'idea', idea_id, str(evaluator_id))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'That evaluator is already assigned')
    return go(f'/ideas/{idea_id}')

@app.post('/ideas/{idea_id}/score')
def score(
    request: Request, idea_id: int,
    criterion_id: int = Form(...), value: int = Form(...),
    comment: str = Form(''), db: DbSession = Depends(db_dep)
):
    csrf(request)
    u = need_user(request, db, ('evaluator',))
    idea = db.get(Idea, idea_id)
    criterion = db.get(Criterion, criterion_id)
    if not idea or idea.status != 'under_review' or not criterion or not criterion.is_active:
        raise HTTPException(409, 'Review is not open')
    if not assigned(db, idea_id, u.id):
        raise HTTPException(403, 'You are not assigned to this idea')
    if db.scalar(select(EvaluationReview.id).where(
        EvaluationReview.idea_id == idea_id,
        EvaluationReview.evaluator_id == u.id
    )):
        raise HTTPException(409, 'You already signed off your scorecard')
    if not 0 <= value <= 10:
        raise HTTPException(422, 'Score must be 0–10')
    rec = db.scalar(select(Score).where(
        Score.idea_id == idea_id,
        Score.evaluator_id == u.id,
        Score.criterion_id == criterion_id
    ))
    if not rec:
        rec = Score(
            idea_id=idea_id, evaluator_id=u.id,
            criterion_id=criterion_id, value=value,
            comment=comment[:2000]
        )
        db.add(rec)
    else:
        rec.value = value
        rec.comment = comment[:2000]
    audit(db, u, 'evaluation.score', 'idea', idea_id)
    db.commit()
    return go(f'/ideas/{idea_id}')

@app.post('/ideas/{idea_id}/review')
def submit_review(
    request: Request, idea_id: int,
    recommendation: str = Form(...),
    notes: str = Form(''),
    db: DbSession = Depends(db_dep)
):
    csrf(request)
    u = need_user(request, db, ('evaluator',))
    idea = db.get(Idea, idea_id)
    if not idea or idea.status != 'under_review':
        raise HTTPException(409, 'Evaluation is not open')
    if not assigned(db, idea_id, u.id):
        raise HTTPException(403)
    if recommendation not in ('approve', 'reject'):
        raise HTTPException(422, 'Choose a recommendation')
    if db.scalar(select(EvaluationReview.id).where(
        EvaluationReview.idea_id == idea_id,
        EvaluationReview.evaluator_id == u.id
    )):
        raise HTTPException(409, 'Review already submitted')
    score_value = review_score(db, idea_id, u.id)
    db.add(EvaluationReview(
        idea_id=idea_id, evaluator_id=u.id,
        recommendation=recommendation,
        weighted_score=score_value,
        notes=notes.strip()[:3000]
    ))
    db.flush()
    audit(db, u, 'evaluation.submit', 'idea', idea_id, f'{recommendation}: {score_value}')
    if all_reviews_complete(db, idea_id):
        move_idea(db, idea, u, 'review_complete', 'All assigned evaluations completed')
        broadcast(db, 'adjudicator', f'{idea.reference} is ready for final adjudication.', f'/ideas/{idea.id}')
    else:
        broadcast(db, 'admin', f'An evaluator completed a review for {idea.reference}.', f'/ideas/{idea.id}')
    db.commit()
    return go(f'/ideas/{idea.id}')

@app.post('/ideas/{idea_id}/request-feedback')
def request_feedback(
    request: Request, idea_id: int,
    message: str = Form(...), db: DbSession = Depends(db_dep)
):
    csrf(request)
    u = need_user(request, db, ('evaluator',))
    idea = db.get(Idea, idea_id)
    if not idea or idea.status != 'under_review':
        raise HTTPException(409, 'Review is not open')
    if not assigned(db, idea_id, u.id):
        raise HTTPException(403)
    if not 10 <= len(message.strip()) <= 5000:
        raise HTTPException(422, 'Explain what information is required (10–5000 characters)')
    db.add(Feedback(idea_id=idea_id, author_id=u.id, message=message.strip()))
    move_idea(db, idea, u, 'feedback_requested', 'Evaluator requested clarification')
    audit(db, u, 'evaluation.feedback_request', 'idea', idea_id)
    db.commit()
    return go(f'/ideas/{idea.id}')

@app.post('/ideas/{idea_id}/classification')
def classify(request: Request, idea_id: int, priority: str = Form(...), db: DbSession = Depends(db_dep)):
    csrf(request)
    u = need_user(request, db, ('admin',))
    idea = db.get(Idea, idea_id)
    if not idea or idea.status == 'draft':
        raise HTTPException(404)
    if priority not in ('normal', 'high', 'urgent'):
        raise HTTPException(422)
    cls = db.get(IdeaClassification, idea_id)
    if cls is None:
        cls = IdeaClassification(idea_id=idea_id)
        db.add(cls)
    cls.priority = priority
    audit(db, u, 'idea.priority', 'idea', idea_id, priority)
    db.commit()
    return go(f'/ideas/{idea_id}')

@app.post('/ideas/{idea_id}/attachments')
async def upload(
    request: Request, idea_id: int,
    file: UploadFile = File(...), db: DbSession = Depends(db_dep)
):
    csrf(request)
    u = need_user(request, db, ('submitter',))
    idea = db.get(Idea, idea_id)
    if not idea or idea.owner_id != u.id:
        raise HTTPException(404)
    if idea.status not in ('submitted', 'feedback_requested'):
        raise HTTPException(409, 'Files cannot be modified at this stage')
    ext = Path(file.filename or '').suffix.lower()
    allowed = {
        '.pdf': 'application/pdf',
        '.png': 'image/png',
        '.jpg': 'image/jpeg',
        '.jpeg': 'image/jpeg',
        '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    }
    if ext not in allowed:
        raise HTTPException(415, 'Only PDF, DOCX, PNG and JPG documents are accepted')
    data = await file.read(MAX_DOCUMENT_BYTES + 1)
    if len(data) > MAX_DOCUMENT_BYTES:
        raise HTTPException(413, f'Maximum file size is {MAX_DOCUMENT_LABEL}')
    if ext == '.docx':
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                files = {member.filename for member in archive.infolist()}
                if not {'[Content_Types].xml', 'word/document.xml'}.issubset(files):
                    raise ValueError()
                if sum(member.file_size for member in archive.infolist()) > 30 * 1024 * 1024:
                    raise ValueError()
        except (zipfile.BadZipFile, ValueError, OverflowError):
            raise HTTPException(415, 'Invalid Word document')
    elif not (
        data.startswith(b'%PDF-') if ext == '.pdf'
        else data.startswith(b'\x89PNG\r\n\x1a\n') if ext == '.png'
        else data.startswith(b'\xff\xd8\xff')
    ):
        raise HTTPException(415, 'File content does not match extension')
    key = uuid.uuid4().hex + ext
    save_file(db, key, data)
    db.add(Attachment(
        idea_id=idea_id, uploader_id=u.id,
        filename=Path(file.filename or 'document').name[:255],
        storage_key=key,
        content_type=allowed[ext],
        byte_size=len(data)
    ))
    audit(db, u, 'attachment.upload', 'idea', idea_id)
    db.commit()
    return go(f'/ideas/{idea_id}')

@app.get('/attachments/{attachment_id}')
def download(request: Request, attachment_id: int, db: DbSession = Depends(db_dep)):
    u = need_user(request, db)
    record = db.get(Attachment, attachment_id)
    if not record:
        raise HTTPException(404)
    idea = db.get(Idea, record.idea_id)
    if not can_access_idea(db, u, idea):
        raise HTTPException(404)
    return serve_file(db, record.storage_key, filename=record.filename)

@app.get('/api/v1/me')
def api_me(request: Request, db: DbSession = Depends(db_dep)):
    u = need_user(request, db)
    return {
        'id': u.id, 'name': u.first_name + ' ' + u.last_name,
        'email': u.email, 'role': u.role, 'verified': u.verified
    }

@app.get('/api/v1/ideas')
def api_ideas(request: Request, db: DbSession = Depends(db_dep)):
    u = need_user(request, db)
    if u.role == 'submitter':
        ideas = list(db.scalars(select(Idea).where(Idea.owner_id == u.id)))
    elif u.role == 'evaluator':
        # Read-only review library includes all submitted proposals; scoring remains
        # restricted to explicit assignments by the protected scoring endpoints.
        ideas = list(db.scalars(
            select(Idea).where(Idea.status != 'draft')
            .order_by(Idea.id.desc()).limit(200)
        ))
    elif u.role == 'adjudicator':
        ideas = list(db.scalars(
            select(Idea).where(Idea.status.in_(
                ('review_complete', 'approved', 'awarded', 'rejected')
            )).limit(200)
        ))
    elif u.role == 'admin':
        ideas = list(db.scalars(select(Idea).where(Idea.status != 'draft').limit(200)))
    else:
        raise HTTPException(403)
    return [{
        'id': i.id, 'reference': i.reference, 'title': i.title,
        'status': i.status, 'created_at': i.created_at.isoformat()
    } for i in ideas]

@app.get('/api/v1/notifications')
def notifications(request: Request, db: DbSession = Depends(db_dep)):
    u = need_user(request, db)
    return [
        {'id': n.id, 'text': n.text, 'link': n.link, 'read': bool(n.read_at)}
        for n in db.scalars(
            select(Notification).where(Notification.user_id == u.id)
            .order_by(Notification.id.desc()).limit(50)
        )
    ]

@app.get('/api/v1/notifications/unread-count')
def notifications_unread_count(request: Request, db: DbSession = Depends(db_dep)):
    u = need_user(request, db)
    unread = db.scalar(
        select(func.count()).select_from(Notification).where(
            Notification.user_id == u.id,
            Notification.read_at.is_(None)
        )
    ) or 0
    return {'unread': unread}

@app.post('/api/v1/notifications/{notification_id}/read')
def notification_read(
    request: Request, notification_id: int,
    db: DbSession = Depends(db_dep)
):
    csrf(request)
    u = need_user(request, db)
    n = db.get(Notification, notification_id)
    if not n or n.user_id != u.id:
        raise HTTPException(404)
    if n.read_at is None:
        n.read_at = now()
        db.commit()
    return {'ok': True}

@app.post('/preferences')
def preferences(
    request: Request,
    email_updates: str = Form(''),
    sms_updates: str = Form(''),
    return_to: str = Form('dashboard'),
    db: DbSession = Depends(db_dep)
):
    csrf(request)
    u = need_user(request, db)
    rec = db.get(Preference, u.id)
    if not rec:
        rec = Preference(user_id=u.id)
        db.add(rec)
    rec.email_updates = email_updates == 'on'
    # SMS requires a separately configured gateway; don't advertise nonexistent delivery.
    rec.sms_updates = False
    audit(db, u, 'preference.update')
    db.commit()
    return go('/alerts?updated=1' if return_to == 'alerts' else '/dashboard')

@app.get('/alerts', response_class=HTMLResponse)
def alerts_settings(request: Request, db: DbSession = Depends(db_dep)):
    user = need_user(request, db)
    preference = db.get(Preference, user.id)
    return render(request, 'alerts.html', user=user, prefs=preference,
                  updated=request.query_params.get('updated') == '1')

@app.get('/notifications', response_class=HTMLResponse)
def notifications_page(request: Request, db: DbSession = Depends(db_dep)):
    u = need_user(request, db)
    items = list(db.scalars(
        select(Notification).where(Notification.user_id == u.id)
        .order_by(Notification.id.desc()).limit(100)
    ))
    unread_total = db.scalar(
        select(func.count()).select_from(Notification).where(
            Notification.user_id == u.id,
            Notification.read_at.is_(None)
        )
    ) or 0
    return render(
        request, 'notifications.html', user=u,
        notifications=items, unread_total=unread_total
    )

@app.post('/notifications/{notification_id}/read')
def notifications_mark_read(
    request: Request, notification_id: int,
    db: DbSession = Depends(db_dep)
):
    csrf(request)
    u = need_user(request, db)
    item = db.get(Notification, notification_id)
    if not item or item.user_id != u.id:
        raise HTTPException(404)
    if item.read_at is None:
        item.read_at = now()
        db.commit()
    return go('/notifications')

@app.post('/notifications/{notification_id}/open')
def notifications_open(
    request: Request, notification_id: int,
    db: DbSession = Depends(db_dep)
):
    csrf(request)
    u = need_user(request, db)
    item = db.get(Notification, notification_id)
    if not item or item.user_id != u.id:
        raise HTTPException(404)
    if item.read_at is None:
        item.read_at = now()
        db.commit()
    target = item.link or '/dashboard'
    if not target.startswith('/') or target.startswith('//') or '\\' in target or any(ord(ch) < 32 for ch in target):
        target = '/dashboard'
    return go(target)

@app.post('/notifications/read-all')
def notifications_mark_all_read(request: Request, db: DbSession = Depends(db_dep)):
    csrf(request)
    u = need_user(request, db)
    for item in db.scalars(select(Notification).where(
        Notification.user_id == u.id,
        Notification.read_at.is_(None)
    )):
        item.read_at = now()
    db.commit()
    return go('/notifications')

@app.get('/policies/{kind}', response_class=HTMLResponse)
def policies(request: Request, kind: str):
    if kind not in ('terms', 'privacy'):
        raise HTTPException(404)
    return render(request, 'policy.html', kind=kind)

@app.get('/faq', response_class=HTMLResponse)
def faq(request: Request, db: DbSession = Depends(db_dep)):
    items = list(db.scalars(
        select(Content).where(Content.kind == 'faq', Content.published == True)
    ))
    assets = list(db.scalars(select(PortalAsset).order_by(PortalAsset.id.desc())))
    contacts = list(db.scalars(
        select(Content).where(
            Content.kind == 'regulator',
            Content.published.is_(True)
        ).order_by(Content.title)
    ))
    return render(
        request, 'faq.html',
        items=items, assets=assets, contacts=contacts,
        application_items=list(db.scalars(select(Content).where(
            Content.kind == 'application', Content.published.is_(True)
        ).order_by(Content.id.desc())))
    )

@app.post('/admin/help/articles')
def publish_help_article(
    request: Request,
    kind: str = Form(...),
    title: str = Form(...),
    body: str = Form(...),
    article_id: int = Form(0),
    db: DbSession = Depends(db_dep)
):
    csrf(request)
    actor = need_user(request, db, ('admin',))
    rate(db, 'help-content:' + str(actor.id), 35, 60)
    kind = kind.strip()
    title = title.strip()
    body = body.strip()
    if kind not in ('faq', 'regulator') or not (5 <= len(title) <= 200) or not (10 <= len(body) <= 4000):
        raise HTTPException(422, 'Enter a complete help title and answer or contact information.')
    if article_id:
        article = db.get(Content, article_id)
        if not article or article.kind not in ('faq', 'regulator'):
            raise HTTPException(404)
        article.kind = kind
        article.title = title
        article.body = body
    else:
        article = Content(kind=kind, title=title, body=body, published=True)
        db.add(article)
        db.flush()
    audit(db, actor, 'help.article_save', 'content', article.id, kind)
    db.commit()
    return go('/admin#help-content')

@app.post('/admin/help/articles/{article_id}/delete')
def delete_help_article(
    request: Request, article_id: int,
    db: DbSession = Depends(db_dep)
):
    csrf(request)
    actor = need_user(request, db, ('admin',))
    article = db.get(Content, article_id)
    if not article or article.kind not in ('faq', 'regulator'):
        raise HTTPException(404)
    article.published = False
    audit(db, actor, 'help.article_unpublish', 'content', article.id, article.kind)
    db.commit()
    return go('/admin#help-content')

@app.post('/admin/application-content')
def save_application_content(
    request: Request, title: str = Form(...), body: str = Form(...),
    article_id: int = Form(0), db: DbSession = Depends(db_dep)
):
    """Administrator-owned editable application instructions and required document rules."""
    csrf(request)
    actor = need_user(request, db, ('admin',))
    rate(db, 'application-content:' + str(actor.id), 25, 60)
    title, body = title.strip(), body.strip()
    if not 5 <= len(title) <= 200 or not 10 <= len(body) <= 4000:
        raise HTTPException(422, 'A title (5–200) and description (10–4000) are required.')
    if article_id:
        item = db.get(Content, article_id)
        if not item or item.kind != 'application':
            raise HTTPException(404)
        item.title, item.body, item.published = title, body, True
        action = 'portal.application_content_update'
    else:
        item = Content(kind='application', title=title, body=body, published=True)
        db.add(item)
        db.flush()
        action = 'portal.application_content_create'
    audit(db, actor, action, 'content', item.id)
    db.commit()
    return go('/admin#application-content')

@app.post('/admin/application-content/{article_id}/delete')
def unpublish_application_content(
    request: Request, article_id: int, db: DbSession = Depends(db_dep)
):
    csrf(request)
    actor = need_user(request, db, ('admin',))
    item = db.get(Content, article_id)
    if not item or item.kind != 'application':
        raise HTTPException(404)
    item.published = False
    audit(db, actor, 'portal.application_content_unpublish', 'content', item.id)
    db.commit()
    return go('/admin#application-content')

@app.post('/admin/application-fields')
def save_application_field(
    request: Request, label: str = Form(...), hint: str = Form(''),
    required: str = Form(''), field_id: int = Form(0),
    db: DbSession = Depends(db_dep)
):
    """Manage custom paragraph questions without changing fixed Idea 360 stages."""
    csrf(request)
    actor = need_user(request, db, ('admin',))
    label, hint = label.strip(), hint.strip()
    if not 5 <= len(label) <= 150 or len(hint) > 500:
        raise HTTPException(422, 'Question label must be 5–150 characters; guidance up to 500 characters.')
    settings = json.dumps({'hint': hint, 'required': required == 'yes'})
    if field_id:
        field = db.get(Content, field_id)
        if not field or field.kind != 'application_field':
            raise HTTPException(404)
        field.title, field.body, field.published = label, settings, True
        event = 'portal.application_field_update'
    else:
        field = Content(kind='application_field', title=label, body=settings, published=True)
        db.add(field)
        db.flush()
        event = 'portal.application_field_create'
    audit(db, actor, event, 'content', field.id)
    db.commit()
    return go('/admin#application-fields')

@app.post('/admin/application-fields/{field_id}/delete')
def unpublish_application_field(request: Request, field_id: int, db: DbSession = Depends(db_dep)):
    csrf(request)
    actor = need_user(request, db, ('admin',))
    field = db.get(Content, field_id)
    if not field or field.kind != 'application_field':
        raise HTTPException(404)
    field.published = False
    audit(db, actor, 'portal.application_field_unpublish', 'content', field.id)
    db.commit()
    return go('/admin#application-fields')

@app.get('/admin/agents', response_class=HTMLResponse)
def super_admin_agents(request: Request, db: DbSession = Depends(db_dep)):
    """Read-only consultant directory for super administrators.

    Account role/status edits stay on the existing audited /admin endpoints.
    """
    actor = need_user(request, db, ('admin',))
    if not actor.is_super_admin:
        raise HTTPException(403, 'Account directory requires a super administrator')
    agents = list(db.scalars(
        select(User).where(User.role == 'agent').order_by(User.first_name, User.last_name, User.id)
    ))
    return render(request, 'super_admin_agents.html', user=actor, agents=agents,
                  active_agents=sum(bool(agent.is_active) for agent in agents),
                  verified_agents=sum(bool(agent.verified) for agent in agents))

@app.get('/admin/system', response_class=HTMLResponse)
def system_management(request: Request, db: DbSession = Depends(db_dep)):
    u = need_user(request, db, ('admin',))
    if not u.is_super_admin: raise HTTPException(403)
    # Return only non-sensitive configuration indicators, never secret values.
    from .database import DATABASE_URL
    backend = 'SQLite (local)' if DATABASE_URL.startswith('sqlite') else ('PostgreSQL (Neon)' if DATABASE_URL.startswith('postgresql') else 'MySQL (server)')
    db.scalar(select(func.count(User.id))) # healthy DB read
    provider=os.getenv('MAIL_PROVIDER','auto').lower()
    has_mail=(provider == 'resend' and bool(os.getenv('RESEND_API_KEY')) or
              provider == 'brevo' and bool(os.getenv('BREVO_API_KEY')) or
              provider in ('auto','smtp') and bool(os.getenv('SMTP_HOST')) or
              os.getenv('APP_ENV','local') == 'local' and provider in ('local','auto'))
    info=[('Environment',os.getenv('APP_ENV','local')),
          ('Database engine',backend),('Email provider',provider),
          ('Email delivery readiness','Configured' if has_mail else 'Needs setup'),
          ('Login email OTP','Enabled' if login_otp_enabled() else 'Disabled (demo mode)'),
          ('Attachment storage','Database' if DATABASE_STORAGE else 'Local files'),
          ('Secure cookies','Enabled' if os.getenv('COOKIE_SECURE','false')=='true' else 'Local HTTP mode')]
    return render(request,'super_admin_system.html',user=u,system_info=info)


@app.get('/admin', response_class=HTMLResponse)
def admin(
    request: Request, db: DbSession = Depends(db_dep),
    q: str = '', account_role: str = 'all', page: int = 1
):
    u = need_user(request, db, ('admin',))
    q = q.strip()[:100]
    if account_role != 'all' and account_role not in ROLE_NAMES:
        raise HTTPException(422, 'Invalid account type filter')
    page = min(max(page, 1), 100000)
    account_query = select(User)
    if q:
        safe = q.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
        mask = '%' + safe + '%'
        account_query = account_query.where(or_(
            User.first_name.ilike(mask, escape='\\'),
            User.last_name.ilike(mask, escape='\\'),
            User.email.ilike(mask, escape='\\')
        ))
    if account_role != 'all':
        account_query = account_query.where(User.role == account_role)
    account_total = db.scalar(
        select(func.count()).select_from(account_query.subquery())
    ) or 0
    page_size = 40
    users = list(db.scalars(
        account_query.order_by(User.id.desc())
        .offset((page - 1) * page_size).limit(page_size)
    ))
    criteria = list(db.scalars(select(Criterion)))
    return render(
        request, 'admin.html', user=u, users=users,
        items=[], criteria=criteria,
        agents=list(db.scalars(select(User).where(
            User.role == 'agent',
            User.is_active.is_(True),
            User.verified.is_(True)
        ))),
        tasks=list(db.scalars(
            select(AgentTask).order_by(AgentTask.id.desc()).limit(30)
        )),
        ideas_count=db.scalar(select(func.count()).select_from(Idea)),
        weight_total=round(sum(c.weight for c in criteria if c.is_active), 2),
        assets=list(db.scalars(
            select(PortalAsset).order_by(PortalAsset.id.desc())
        )),
        application_items=list(db.scalars(select(Content).where(
            Content.kind == 'application', Content.published.is_(True)
        ).order_by(Content.id.desc()))),
        application_fields=[{
            'id': row.id, 'label': row.title,
            'hint': json.loads(row.body).get('hint', ''),
            'required': json.loads(row.body).get('required', False)
        } for row in db.scalars(select(Content).where(
            Content.kind == 'application_field', Content.published.is_(True)
        ).order_by(Content.id))],
        help_articles=list(db.scalars(
            select(Content).where(
                Content.kind.in_(('faq', 'regulator')),
                Content.published.is_(True)
            ).order_by(Content.kind, Content.title)
        )),
        account_q=q,
        account_role=account_role,
        account_page=page,
        account_total=account_total,
        account_has_next=(page * page_size < account_total)
    )

@app.post('/admin/users/{user_id}/role')
def admin_change_role(
    request: Request, user_id: int,
    role: str = Form(...), reason: str = Form(''),
    db: DbSession = Depends(db_dep)
):
    csrf(request)
    actor = need_user(request, db, ('admin',))
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(404)
    if role not in ROLE_NAMES:
        raise HTTPException(422, 'Invalid role')
    if not actor.is_super_admin:
        raise HTTPException(403, 'Only the super administrator may change account roles')
    if target.is_super_admin:
        raise HTTPException(403, 'The super administrator account cannot be reassigned')
    if actor.id == target.id:
        raise HTTPException(409, 'Administrators cannot change their own role')
    if target.role == 'admin' and role != 'admin' and not actor.is_super_admin:
        raise HTTPException(403)
    if target.role == 'evaluator' and role != 'evaluator' and db.scalar(
        select(Assignment.id).where(Assignment.evaluator_id == target.id)
    ):
        raise HTTPException(409, 'Reassign this evaluator’s cases before changing their role')
    if not target.verified and role != 'submitter':
        raise HTTPException(409, 'Verify the account before assigning a staff role')
    reason = reason.strip()
    if len(reason) > 300:
        raise HTTPException(422, 'Change reason is too long')
    if target.role == role:
        return go('/admin#accounts')
    old = target.role
    target.role = role
    details = f'{old} to {role}' + (f' | Reason: {reason}' if reason else '')
    audit(db, actor, 'user.role', 'user', target.id, details)
    for sess in list(db.scalars(
        select(Session).where(Session.user_id == target.id)
    )):
        db.delete(sess)
    db.commit()
    return go('/admin')

@app.post('/admin/users/{user_id}/status')
def admin_account_state(
    request: Request, user_id: int,
    enabled: str = Form(...), db: DbSession = Depends(db_dep)
):
    csrf(request)
    actor = need_user(request, db, ('admin',))
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(404)
    if target.id == actor.id:
        raise HTTPException(409, 'Cannot disable your own account')
    if target.is_super_admin:
        raise HTTPException(403, 'The super administrator account is protected')
    if target.role != 'submitter' and not actor.is_super_admin:
        raise HTTPException(403, 'Only the super administrator may change staff access')
    if enabled not in ('yes', 'no'):
        raise HTTPException(422)
    target.is_active = enabled == 'yes'
    if not target.is_active:
        for sess in list(db.scalars(
            select(Session).where(Session.user_id == target.id)
        )):
            db.delete(sess)
    audit(db, actor, 'user.active', 'user', target.id, enabled)
    db.commit()
    return go('/admin')

@app.post('/admin/users/{user_id}/remove')
def remove_account(request: Request, user_id: int, confirm: str = Form(...), db: DbSession = Depends(db_dep)):
    csrf(request)
    actor = need_user(request, db, ('admin',))
    target = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if not target or target.is_super_admin or target.is_active or confirm != 'REMOVE':
        raise HTTPException(409, 'Disable an eligible account and confirm removal first')
    for table in Base.metadata.tables.values():
        for fk in table.foreign_keys:
            if fk.target_fullname == 'users.id' and table not in (Session.__table__, Preference.__table__, AuthToken.__table__):
                if db.scalar(select(func.count()).select_from(table).where(fk.parent == user_id)):
                    raise HTTPException(409, 'This account has linked records and must remain disabled')
    for model in (Session, Preference, AuthToken):
        db.execute(delete(model).where(model.user_id == user_id))
    db.delete(target)
    audit(db, actor, 'user.remove', 'user', user_id)
    db.commit()
    return go('/admin#accounts')

@app.post('/admin/assets')
async def admin_asset_upload(
    request: Request, title: str = Form(...),
    file: UploadFile = File(...), db: DbSession = Depends(db_dep)
):
    csrf(request)
    user = need_user(request, db, ('admin',))
    if not 3 <= len(title.strip()) <= 150:
        raise HTTPException(422, 'Enter a document title')
    if Path(file.filename or '').suffix.lower() != '.pdf':
        raise HTTPException(415, 'Only PDF application documents are supported')
    payload = await file.read(MAX_DOCUMENT_BYTES + 1)
    if len(payload) > MAX_DOCUMENT_BYTES:
        raise HTTPException(413, f'Maximum file size is {MAX_DOCUMENT_LABEL}')
    if not payload.startswith(b'%PDF-'):
        raise HTTPException(415, 'Invalid PDF file')
    key = uuid.uuid4().hex + '.pdf'
    save_file(db, key, payload)
    db.add(PortalAsset(
        title=title.strip(),
        filename=Path(file.filename).name[:255],
        storage_key=key,
        byte_size=len(payload)
    ))
    audit(db, user, 'portal.asset_upload')
    db.commit()
    return go('/admin#documents')

@app.post('/admin/assets/{asset_id}/update')
async def admin_asset_update(
    request: Request, asset_id: int, title: str = Form(...),
    file: UploadFile | None = File(None), db: DbSession = Depends(db_dep)
):
    """Update or replace an application PDF; preserve its stable public link."""
    csrf(request)
    actor = need_user(request, db, ('admin',))
    asset = db.get(PortalAsset, asset_id)
    if not asset:
        raise HTTPException(404)
    title = title.strip()
    if not 3 <= len(title) <= 150:
        raise HTTPException(422, 'Enter a document title')
    if file is not None and file.filename:
        if Path(file.filename).suffix.lower() != '.pdf':
            raise HTTPException(415, 'Only PDF application documents are supported')
        payload = await file.read(MAX_DOCUMENT_BYTES + 1)
        if len(payload) > MAX_DOCUMENT_BYTES:
            raise HTTPException(413, f'Maximum file size is {MAX_DOCUMENT_LABEL}')
        if not payload.startswith(b'%PDF-'):
            raise HTTPException(415, 'Invalid PDF file')
        new_key = uuid.uuid4().hex + '.pdf'
        save_file(db, new_key, payload)
        old_key = asset.storage_key
        asset.storage_key = new_key
        asset.filename = Path(file.filename).name[:255]
        asset.byte_size = len(payload)
    else:
        old_key = None
    asset.title = title
    audit(db, actor, 'portal.asset_update', 'asset', asset.id,
          'File replaced' if old_key else 'Title updated')
    if old_key and DATABASE_STORAGE:
        delete_file(db, old_key)
    try:
        db.commit()
    except Exception:
        db.rollback()
        if old_key and not DATABASE_STORAGE:
            delete_file(db, new_key)
        raise
    if old_key and not DATABASE_STORAGE:
        delete_file(db, old_key)
    return go('/admin#documents')

@app.get('/resources/{asset_id}')
def portal_asset_download(asset_id: int, db: DbSession = Depends(db_dep)):
    asset = db.get(PortalAsset, asset_id)
    if not asset:
        raise HTTPException(404)
    return serve_file(db, asset.storage_key, filename=asset.filename)

@app.post('/admin/assets/{asset_id}/delete')
def admin_asset_delete(
    request: Request, asset_id: int,
    db: DbSession = Depends(db_dep)
):
    csrf(request)
    user = need_user(request, db, ('admin',))
    asset = db.get(PortalAsset, asset_id)
    if not asset:
        raise HTTPException(404)
    key = asset.storage_key
    db.delete(asset)
    audit(db, user, 'portal.asset_delete', 'asset', asset_id)
    delete_file(db, key)
    db.commit()
    return go('/admin#documents')

@app.post('/admin/agents/dispatch')
def dispatch_agent(
    request: Request,
    agent_id: int = Form(...),
    subject: str = Form(...),
    instructions: str = Form(...),
    db: DbSession = Depends(db_dep)
):
    csrf(request)
    admin_user = need_user(request, db, ('admin',))
    agent_user = db.get(User, agent_id)
    if not agent_user or agent_user.role != 'agent' or not agent_user.is_active or not agent_user.verified:
        raise HTTPException(422, 'Choose an active consultant')
    subject = subject.strip()
    instructions = instructions.strip()
    if not (5 <= len(subject) <= 150 and 10 <= len(instructions) <= 3000):
        raise HTTPException(422, 'Enter a subject and instructions')
    task = AgentTask(
        created_by=admin_user.id,
        agent_id=agent_id,
        subject=subject,
        instructions=instructions
    )
    db.add(task)
    db.flush()
    notify(db, agent_id, f'New task: {subject}', '/dashboard#my-tasks')
    audit(db, admin_user, 'agent.task_assign', 'agent_task', task.id)
    db.commit()
    return go('/admin#agent-dispatch')

@app.post('/agent/tasks/{task_id}/status')
def update_agent_task(
    request: Request, task_id: int,
    state: str = Form(...), db: DbSession = Depends(db_dep)
):
    csrf(request)
    agent_user = need_user(request, db, ('agent',))
    task = db.get(AgentTask, task_id)
    if not task or task.agent_id != agent_user.id:
        raise HTTPException(404, 'Task not found')
    transitions = {
        'assigned': {'acknowledged'},
        'acknowledged': {'completed'},
        'completed': set()
    }
    if state not in transitions.get(task.state, set()):
        raise HTTPException(409, 'Complete tasks in order')
    task.state = state
    task.updated_at = now()
    notify(db, task.created_by, f'Task #{task.id} is {state}.', '/admin#agent-dispatch')
    audit(db, agent_user, 'agent.task_status', 'agent_task', task.id, state)
    db.commit()
    return go('/dashboard#my-tasks')

@app.post('/chat/{room_id}/assign')
def assign_chat_agent(
    request: Request, room_id: int,
    agent_id: int = Form(...), db: DbSession = Depends(db_dep)
):
    csrf(request)
    admin_user = need_user(request, db, ('admin',))
    room = db.get(ChatRoom, room_id)
    agent_user = db.get(User, agent_id)
    if not room or room.state not in ('waiting', 'open') or room.agent_id is not None:
        raise HTTPException(409, 'Only unassigned conversations can be assigned')
    if not agent_user or agent_user.role != 'agent' or not agent_user.is_active or not agent_user.verified:
        raise HTTPException(422, 'Select an active consultant')
    room.agent_id = agent_id
    room.state = 'active'
    db.add(ChatNotice(
        room_id=room.id,
        text=f'You are now connected with {agent_user.first_name}, a CEDA consultant.'
    ))
    notify(db, room.user_id, 'A consultant connected to your conversation.', f'/chat/{room.id}')
    notify(db, agent_id, f'You have been assigned conversation #{room.id}.', f'/chat/{room.id}')
    audit(db, admin_user, 'chat.assign', 'chat', room.id, str(agent_id))
    db.commit()
    return go(f'/chat/{room_id}')

@app.get('/admin/audit', response_class=HTMLResponse)
def admin_audit(request: Request, db: DbSession = Depends(db_dep)):
    u = need_user(request, db, ('admin',))
    logs = list(db.scalars(select(Audit).order_by(Audit.id.desc()).limit(200)))
    return render(request, 'audit.html', user=u, logs=logs)

@app.post('/admin/criteria')
def criteria_edit(
    request: Request, name: str = Form(...),
    weight: float = Form(...), db: DbSession = Depends(db_dep)
):
    csrf(request)
    u = need_user(request, db, ('admin',))
    if not 0 < weight <= 100:
        raise HTTPException(422)
    if db.scalar(select(Idea.id).where(
        Idea.status.in_(('under_review', 'review_complete'))
    ).limit(1)):
        raise HTTPException(409, 'Cannot change scoring weights during an active or pending adjudication review')
    rec = db.scalar(select(Criterion).where(Criterion.name == name.strip()[:150]))
    if rec:
        rec.weight = weight
    else:
        db.add(Criterion(name=name.strip()[:150], weight=weight))
    audit(db, u, 'criterion.edit')
    db.commit()
    return go('/admin')

def chat_analytics(db):
    """Chat reporting: status counts, unique applicants, response minutes, agent workload."""
    rooms = list(db.scalars(select(ChatRoom)))
    statuses = {status: sum(r.state == status for r in rooms)
                for status in ('waiting', 'active', 'open', 'closed')}
    agent_counts = {}
    for room in rooms:
        if room.agent_id is not None:
            agent_counts[room.agent_id] = agent_counts.get(room.agent_id, 0) + 1
    response_minutes = []
    for room in rooms:
        messages = list(db.scalars(select(ChatMessage).where(
            ChatMessage.room_id == room.id).order_by(ChatMessage.created_at, ChatMessage.id)
        ))
        first_agent = next((m for m in messages if room.agent_id and m.sender_id == room.agent_id), None)
        if first_agent:
            response_minutes.append(max(0, (first_agent.created_at - room.created_at).total_seconds() / 60))
    return {
        'total': len(rooms), 'waiting': statuses['waiting'],
        'active': statuses['active'] + statuses['open'], 'closed': statuses['closed'],
        'unique_applicants': len({room.user_id for room in rooms}),
        'avg_first_response_min': round(sum(response_minutes) / len(response_minutes), 1) if response_minutes else None,
        'agent_workloads': sorted(agent_counts.items()),
        'responded': len(response_minutes),
    }

@app.get('/reports/chat.csv')
def export_chat_analytics(request: Request, db: DbSession = Depends(db_dep)):
    user = need_user(request, db, ('admin',))
    sio = io.StringIO()
    writer = csv.writer(sio)
    writer.writerow(['Conversation', 'Status', 'Created (UTC)', 'First agent response (minutes)', 'Agent assigned'])
    for room in db.scalars(select(ChatRoom).order_by(ChatRoom.id)):
        first = db.scalar(select(ChatMessage).where(
            ChatMessage.room_id == room.id, ChatMessage.sender_id == room.agent_id
        ).order_by(ChatMessage.created_at).limit(1)) if room.agent_id else None
        delta = round((first.created_at - room.created_at).total_seconds() / 60, 1) if first else ''
        writer.writerow([room.id, room.state, room.created_at.isoformat(), delta, room.agent_id or ''])
    audit(db, user, 'report.chat_export')
    db.commit()
    return StreamingResponse(iter([sio.getvalue()]), media_type='text/csv',
        headers={'Content-Disposition': 'attachment; filename="ceda_chat_analytics.csv"'})

@app.post('/admin/criteria/{criterion_id}/toggle')
def toggle_criterion(request: Request, criterion_id: int, db: DbSession = Depends(db_dep)):
    csrf(request)
    admin_user = need_user(request, db, ('admin',))
    if db.scalar(select(Idea.id).where(
        Idea.status.in_(('under_review', 'review_complete'))).limit(1)):
        raise HTTPException(409, 'Do not change scoring criteria while evaluations or adjudication are pending')
    criterion = db.get(Criterion, criterion_id)
    if not criterion:
        raise HTTPException(404)
    if criterion.is_active and (db.scalar(select(func.count()).select_from(Criterion).where(
        Criterion.is_active.is_(True))) or 0) <= 1:
        raise HTTPException(409, 'At least one active scoring criterion is required')
    criterion.is_active = not criterion.is_active
    audit(db, admin_user, 'criterion.toggle', 'criterion', criterion.id,
          'enabled' if criterion.is_active else 'disabled')
    db.commit()
    return go('/admin#evaluations')

@app.get('/reports', response_class=HTMLResponse)
def reports(request: Request, db: DbSession = Depends(db_dep)):
    u = need_user(request, db, ('admin', 'adjudicator'))
    states = db.execute(
        select(Idea.status, func.count(Idea.id))
        .where(Idea.status != 'draft').group_by(Idea.status)
    ).all()
    count = db.scalar(
        select(func.count()).select_from(User).where(User.role == 'submitter')
    )
    avg = db.scalar(select(func.avg(Score.value)))
    chat_count = db.scalar(select(func.count()).select_from(ChatRoom))
    status_rows = list(db.scalars(
        select(StatusEvent).where(
            StatusEvent.to_status.in_(('submitted', 'review_complete'))
        ).order_by(StatusEvent.idea_id, StatusEvent.created_at)
    ))
    submission_times = {}
    review_durations = []
    for event in status_rows:
        if event.to_status == 'submitted':
            submission_times[event.idea_id] = event.created_at
        elif event.idea_id in submission_times:
            review_durations.append(
                (event.created_at - submission_times[event.idea_id]).total_seconds() / 86400
            )
    avg_review_days = round(
        sum(review_durations) / len(review_durations), 1
    ) if review_durations else None
    return render(
        request, 'reports.html', user=u, states=states,
        participants=count, average=round(avg or 0, 2),
        chat_count=chat_count, avg_review_days=avg_review_days,
        chat_metrics=chat_analytics(db)
    )

@app.get('/reports/export.csv')
def export(request: Request, db: DbSession = Depends(db_dep)):
    u = need_user(request, db, ('admin', 'adjudicator'))
    sio = io.StringIO()
    writer = csv.writer(sio)
    writer.writerow(['Reference', 'Title', 'Status', 'Created', 'Version'])
    for idea in db.scalars(
        select(Idea).where(Idea.status != 'draft').order_by(Idea.id)
    ):
        writer.writerow([
            csv_cell(idea.reference), csv_cell(idea.title), idea.status,
            idea.created_at.isoformat(), idea.version
        ])
    audit(db, u, 'report.export')
    db.commit()
    return StreamingResponse(
        iter([sio.getvalue()]),
        media_type='text/csv',
        headers={'Content-Disposition': 'attachment; filename="innovation_report.csv"'}
    )

def queue_position(db, room):
    if room.state != 'waiting':
        return None
    return db.scalar(
        select(func.count()).select_from(ChatRoom).where(
            ChatRoom.state == 'waiting',
            ChatRoom.id <= room.id
        )
    ) or 1

def chat_event(db, room_id, text):
    db.add(ChatNotice(room_id=room_id, text=text))

def auto_chat_answer(message):
    import re as _re
    words = set(_re.findall(r'[a-z]+', message.lower()))
    if words.intersection({'password', 'reset', 'forgot', 'login', 'signin'}):
        return 'For password assistance, use Forgot password on the sign-in page. A secure reset link will be sent to your registered email.'
    if words.intersection({'idea', 'submit', 'submission', 'proposal', 'apply'}):
        return 'Applicants can open Idea 360 from their dashboard. Complete all five stages in order, review your answers, then submit.'
    if words.intersection({'progress', 'status', 'track', 'update'}):
        return 'You can follow your submitted idea from My submissions on your dashboard. Evaluation decisions and feedback will appear there.'
    if words.intersection({'file', 'upload', 'pdf', 'document'}):
        return 'Open your submission to view its details and upload supporting files where the submission stage permits.'
    return None

def chat_timeline(db, room_id):
    human = list(db.scalars(
        select(ChatMessage).where(ChatMessage.room_id == room_id)
        .order_by(ChatMessage.id)
    ))
    automatic = list(db.scalars(
        select(ChatNotice).where(ChatNotice.room_id == room_id)
        .order_by(ChatNotice.id)
    ))
    return sorted(
        [
            {
                'id': str(m.id),
                'kind': 'human',
                'sender_id': m.sender_id,
                'text': m.text,
                'created_at': m.created_at.isoformat()
            }
            for m in human
        ] + [
            {
                'id': 'n' + str(n.id),
                'kind': 'system',
                'sender_id': None,
                'text': n.text,
                'created_at': n.created_at.isoformat()
            }
            for n in automatic
        ],
        key=lambda item: (item['created_at'], item['kind'], item['id'])
    )

@app.get('/chat', response_class=HTMLResponse)
def chat_page(request: Request, db: DbSession = Depends(db_dep)):
    u = need_user(request, db, ('submitter', 'agent', 'admin'))
    if u.role == 'admin':
        rooms = list(db.scalars(
            select(ChatRoom).order_by(ChatRoom.id.desc()).limit(100)
        ))
    elif u.role == 'agent':
        rooms = list(db.scalars(
            select(ChatRoom).where(
                (ChatRoom.agent_id == u.id) | (ChatRoom.agent_id.is_(None))
            ).order_by(ChatRoom.id.desc()).limit(100)
        ))
    else:
        rooms = list(db.scalars(
            select(ChatRoom).where(ChatRoom.user_id == u.id)
            .order_by(ChatRoom.id.desc()).limit(30)
        ))
    return render(
        request, 'chat.html',
        user=u, rooms=rooms, open_now=consultant_hours(),
        chat_metrics=chat_analytics(db),
        waiting_count=db.scalar(
            select(func.count()).select_from(ChatRoom).where(ChatRoom.state == 'waiting')
        )
    )

@app.post('/chat/start')
def start_chat(request: Request, db: DbSession = Depends(db_dep)):
    csrf(request)
    u = need_user(request, db, ('submitter',))
    rate(db, 'chat-create:' + str(u.id), 8, 60)
    existing = db.scalar(
        select(ChatRoom).where(
            ChatRoom.user_id == u.id,
            ChatRoom.state.in_(('waiting', 'active', 'open'))
        ).order_by(ChatRoom.id.desc())
    )
    if existing:
        return go('/chat/' + str(existing.id))
    room = ChatRoom(user_id=u.id, state='waiting')
    db.add(room)
    db.flush()
    chat_event(
        db, room.id,
        'Your request is in the consultant queue. You can leave a message while you wait.'
    )
    if not consultant_hours():
        chat_event(db, room.id, 'Agents are not available at the moment. Live chat operates Monday to Friday 09:00–16:00 CAT. Your enquiry has been saved for the next working session.')
    else:
        agents_count = db.scalar(select(func.count()).select_from(User).where(
            User.role == 'agent', User.is_active.is_(True), User.verified.is_(True)
        )) or 0
        busy_count = db.scalar(select(func.count()).select_from(ChatRoom).where(
            ChatRoom.state.in_(('active', 'open')), ChatRoom.agent_id.is_not(None)
        )) or 0
        if agents_count == 0 or busy_count >= agents_count * 3:
            chat_event(db, room.id, 'All consultants are currently busy. You are in the waiting queue and will be notified when a consultant joins.')
    audit(db, u, 'chat.queue_join', 'chat', room.id)
    broadcast(db, 'agent', f'New support request #{room.id}', f'/chat/{room.id}')
    db.commit()
    return go('/chat/' + str(room.id))

@app.get('/chat/{room_id}', response_class=HTMLResponse)
def chat_room(request: Request, room_id: int, db: DbSession = Depends(db_dep)):
    u = need_user(request, db, ('submitter', 'agent', 'admin'))
    room = db.get(ChatRoom, room_id)
    if not room or (u.role == 'submitter' and room.user_id != u.id) or (
        u.role == 'agent' and room.agent_id not in (None, u.id)
    ):
        raise HTTPException(404, 'Conversation not found')
    agents = list(db.scalars(
        select(User).where(
            User.role == 'agent',
            User.is_active.is_(True),
            User.verified.is_(True)
        )
    )) if u.role == 'admin' else []
    return render(
        request, 'chat_room.html',
        user=u, room=room,
        events=chat_timeline(db, room_id),
        position=queue_position(db, room),
        open_now=consultant_hours(),
        agents=agents
    )

@app.post('/chat/{room_id}/claim')
def claim_chat(request: Request, room_id: int, db: DbSession = Depends(db_dep)):
    csrf(request)
    u = need_user(request, db, ('agent',))
    if not consultant_hours():
        raise HTTPException(409, 'Live consultants are available on weekdays 09:00–16:00 CAT')
    room = db.scalar(
        select(ChatRoom).where(ChatRoom.id == room_id).with_for_update()
    )
    if not room or room.state != 'waiting' or room.agent_id is not None:
        raise HTTPException(409, 'This request has already been claimed or closed')
    first = db.scalar(
        select(ChatRoom.id).where(ChatRoom.state == 'waiting').order_by(ChatRoom.id)
    )
    if first != room.id:
        raise HTTPException(409, 'Please take the first waiting conversation.')
    active = db.scalar(
        select(func.count()).select_from(ChatRoom).where(
            ChatRoom.agent_id == u.id,
            ChatRoom.state.in_(('active', 'open'))
        )
    )
    if active >= 3:
        raise HTTPException(409, 'Finish an active conversation before taking another (limit: three).')
    room.agent_id = u.id
    room.state = 'active'
    chat_event(db, room.id, f'You are now connected with {u.first_name}, a CEDA consultant.')
    notify(
        db, room.user_id,
        'A consultant has connected to your support conversation.',
        f'/chat/{room.id}'
    )
    audit(db, u, 'chat.claim', 'chat', room.id)
    db.commit()
    return go(f'/chat/{room.id}')

@app.post('/chat/{room_id}/send')
def chat_send(
    request: Request, room_id: int,
    message: str = Form(...), db: DbSession = Depends(db_dep)
):
    csrf(request)
    u = need_user(request, db, ('submitter', 'agent'))
    room = db.scalar(select(ChatRoom).where(ChatRoom.id == room_id).with_for_update())
    if not room or room.state not in ('waiting', 'active', 'open'):
        raise HTTPException(409, 'This conversation is closed')
    if u.role == 'submitter' and room.user_id != u.id:
        raise HTTPException(404)
    if u.role == 'agent' and (
        not consultant_hours() or room.agent_id != u.id or room.state not in ('active', 'open')
    ):
        raise HTTPException(
            403,
            'Only the assigned consultant can reply to an active conversation during service hours'
        )
    text_value = message.strip()
    if not 1 <= len(text_value) <= 3000:
        raise HTTPException(422, 'Enter a message (maximum 3,000 characters)')
    rate(db, 'chat-message:' + str(u.id), 45, 10)
    db.add(ChatMessage(room_id=room_id, sender_id=u.id, text=text_value))
    db.flush()
    if u.role == 'submitter':
        if room.agent_id:
            notify(db, room.agent_id, 'New support message.', f'/chat/{room.id}')
        elif len(list(db.scalars(
            select(ChatMessage.id).where(ChatMessage.room_id == room.id)
        ))) <= 3:
            answer = auto_chat_answer(text_value)
            if answer:
                chat_event(
                    db, room.id,
                    answer + ' A consultant will follow up if you need more help.'
                )
    else:
        notify(db, room.user_id, 'A consultant replied to your enquiry.', f'/chat/{room.id}')
    audit(db, u, 'chat.message', 'chat', room_id)
    db.commit()
    return go('/chat/' + str(room_id))

@app.post('/chat/{room_id}/close')
def close_chat(request: Request, room_id: int, db: DbSession = Depends(db_dep)):
    csrf(request)
    u = need_user(request, db, ('agent', 'submitter'))
    room = db.get(ChatRoom, room_id)
    if not room or (u.role == 'submitter' and room.user_id != u.id) or (
        u.role == 'agent' and room.agent_id != u.id
    ):
        raise HTTPException(404)
    if room.state in ('waiting', 'active', 'open'):
        room.state = 'closed'
        chat_event(db, room.id, 'This conversation has been closed.')
        audit(db, u, 'chat.close', 'chat', room.id)
        notify(db, room.user_id, 'Your support conversation has been closed.', f'/chat/{room.id}')
    db.commit()
    return go('/chat')

@app.get('/api/v1/chat/{room_id}/messages')
def api_chat_messages(
    request: Request, room_id: int,
    db: DbSession = Depends(db_dep)
):
    u = need_user(request, db, ('submitter', 'agent', 'admin'))
    room = db.get(ChatRoom, room_id)
    if not room or (u.role == 'submitter' and room.user_id != u.id) or (
        u.role == 'agent' and room.agent_id not in (None, u.id)
    ):
        raise HTTPException(404)
    return {
        'messages': chat_timeline(db, room_id),
        'state': room.state,
        'position': queue_position(db, room),
        'agent_connected': room.agent_id is not None,
        'live_hours': consultant_hours()
    }

@app.get('/health')
def health():
    try:
        with engine.connect() as connection:
            connection.execute(text('SELECT 1'))
    except Exception:
        raise HTTPException(503, 'Database temporarily unavailable')
    return {'status': 'ok'}

# Idea 360 routes
from .journey_routes import install as install_journey
install_journey(app, need_user, csrf, db_dep, render, go, can_access_idea, broadcast, rate)

# Corporate and administrative routes
from .corporate_routes import install as install_corporate
install_corporate(
    app, need_user, csrf, db_dep, render, go,
    all_reviews_complete, broadcast, rate, client_addr
)

# PDF reporting routes
from .report_export import install as install_report_export
install_report_export(app, need_user, db_dep, can_access_idea)
