import hashlib, hmac, secrets, re
from datetime import timedelta
from .models import now, AuthToken, Session, Audit
from sqlalchemy import select
from fastapi import HTTPException

ROLES=('submitter','evaluator','adjudicator','admin','agent')
def hash_password(value: str) -> str:
    salt=secrets.token_bytes(16)
    digest=hashlib.pbkdf2_hmac('sha256',value.encode(),salt,600000)
    return 'pbkdf2_sha256$600000$'+salt.hex()+'$'+digest.hex()
def verify_password(value: str, encoded: str) -> bool:
    try:
        alg,iters,salt,digest=encoded.split('$')
        if alg!='pbkdf2_sha256':return False
        derived=hashlib.pbkdf2_hmac('sha256',value.encode(),bytes.fromhex(salt),int(iters))
        return hmac.compare_digest(derived,bytes.fromhex(digest))
    except (ValueError,TypeError): return False
def validate_password(password: str):
    if len(password)<12 or len(password)>128 or not re.search('[a-z]',password) or not re.search('[A-Z]',password) or not re.search('[0-9]',password) or not re.search(r'[^A-Za-z0-9]',password):
        raise HTTPException(422,'Password must be 12–128 characters and contain uppercase, lowercase, a number and a symbol.')
def digest_token(token): return hashlib.sha256(token.encode()).hexdigest()
def create_token(db, user_id, purpose, minutes=30):
    raw=secrets.token_urlsafe(32)
    db.add(AuthToken(user_id=user_id,token_hash=digest_token(raw),purpose=purpose,expires_at=now()+timedelta(minutes=minutes)))
    return raw
def consume_token(db,raw,purpose):
    record=db.scalar(select(AuthToken).where(AuthToken.token_hash==digest_token(raw),AuthToken.purpose==purpose,AuthToken.used_at.is_(None),AuthToken.expires_at>now()))
    if not record: raise HTTPException(400,'Invalid or expired link')
    record.used_at=now()
    return record.user_id
def new_session(db,user_id):
    raw=secrets.token_urlsafe(32)
    db.add(Session(user_id=user_id,token_hash=digest_token(raw),expires_at=now()+timedelta(minutes=30)))
    return raw
def audit(db,user,action,kind='',entity_id=None,details=''):
    db.add(Audit(user_id=user.id if user else None,action=action,entity_type=kind,entity_id=entity_id,details=details[:300]))
