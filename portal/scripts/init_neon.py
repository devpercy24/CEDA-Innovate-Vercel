"""One-time fresh Neon database setup. Run from portal, never as a public route."""
import argparse
import getpass
import os
import secrets
from pathlib import Path


DEFAULT_ROLES = ('SUPER_ADMIN', 'ADMIN_1', 'EVALUATOR', 'ADJUDICATOR', 'AGENT', 'APPLICANT')
EXTRA_ADMINS = ('ADMIN_2', 'ADMIN_3', 'ADMIN_4')


def main():
    parser = argparse.ArgumentParser(description='Initialize a fresh Neon database and private demo credentials.')
    parser.add_argument('--custom', action='store_true', help='Choose account emails and passwords interactively; Enter accepts generated defaults.')
    parser.add_argument('--all-admins', action='store_true', help='Also create the three additional original administrator accounts.')
    args = parser.parse_args()
    url = os.getenv('DATABASE_URL_UNPOOLED') or getpass.getpass('Neon DIRECT connection URL (hidden): ').strip()
    if not url.startswith(('postgresql://', 'postgres://', 'postgresql+psycopg://')):
        raise SystemExit('Expected a PostgreSQL connection URL from Neon.')
    from sqlalchemy.engine import make_url
    parsed = make_url(url)
    if '-pooler' in (parsed.host or ''):
        raise SystemExit('Use the direct connection URL with pooling switched OFF.')
    if parsed.query.get('sslmode') not in ('require', 'verify-ca', 'verify-full'):
        raise SystemExit('Neon URL must enable TLS (sslmode=require or stronger).')
    os.environ['DATABASE_URL'] = url
    from sqlalchemy import select
    from app.database import Base, engine, SessionLocal
    from app.models import User
    from app.security import validate_password
    from fastapi import HTTPException
    from scripts.seed import main as seed
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if db.scalar(select(User.id).limit(1)) is not None:
            raise SystemExit('Database already has accounts; refusing to overwrite or reseed. Use a fresh Neon database.')
    target = Path(__file__).resolve().parents[1] / 'instance' / 'NEON_INITIAL_ACCOUNTS.txt'
    if target.exists():
        raise SystemExit('Credential file already exists. Securely move it before initializing another fresh database.')
    roles = DEFAULT_ROLES + EXTRA_ADMINS if args.all_admins else DEFAULT_ROLES
    # Disable unused seed slots, even if inherited from a local .env.
    for role in EXTRA_ADMINS:
        if role not in roles:
            os.environ[f'SEED_{role}_PASSWORD'] = ''
    lines = ['CEDA Innovate — private initial demo credentials', 'Change each password at first login. Share only the intended role privately.', '']
    used_emails = set()
    for role in roles:
        email = ('admin' if role == 'ADMIN_1' else role.lower().replace('_', '.')) + '@example.invalid'
        password = 'CeDa!7' + secrets.token_urlsafe(21)
        if args.custom:
            print(f'\n{role}')
            while True:
                candidate = input(f'Login email [{email}]: ').strip().lower() or email
                from email_validator import validate_email, EmailNotValidError
                try:
                    if candidate != email:
                        candidate = validate_email(candidate, check_deliverability=False).normalized.lower()
                    if candidate in used_emails:
                        raise ValueError('Email is already assigned to another role.')
                except (EmailNotValidError, ValueError) as exc:
                    print(str(exc)); continue
                email = candidate
                break
            while True:
                chosen = getpass.getpass('Password (hidden; Enter generates one): ')
                if not chosen:
                    break
                try:
                    validate_password(chosen)
                except HTTPException as exc:
                    print(exc.detail); continue
                if chosen != getpass.getpass('Confirm password (hidden): '):
                    print('Passwords do not match.'); continue
                password = chosen
                break
        if email in used_emails:
            raise SystemExit('Duplicate login email. No accounts have been seeded.')
        used_emails.add(email)
        os.environ[f'SEED_{role}_EMAIL'] = email
        os.environ[f'SEED_{role}_PASSWORD'] = password
        lines.extend([role, f'Email: {email}', f'Password: {password}', ''])
    target.parent.mkdir(parents=True, exist_ok=True)
    # Write before seed so a successful seed never leaves undisclosed credentials.
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as out:
        out.write('\n'.join(lines))
    seed()
    print(f'Private credentials saved in {target}. Never commit this file.')


if __name__ == '__main__':
    main()
