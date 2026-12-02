"""One-time local MySQL bootstrap and secure demo credential generation.

Requires an existing MySQL Server and an administrator account. Does not touch
other databases and refuses to replace an existing final installation.
"""
from __future__ import annotations

from getpass import getpass
from pathlib import Path
from urllib.parse import quote
import os
import secrets
import sys

import pymysql

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / '.env'
ACCOUNTS = ROOT / 'instance' / 'INITIAL_ACCOUNTS.txt'
DB = 'ceda_innovate_platform'
APP_USER = f'ceda_app_{secrets.token_hex(4)}'  # separate, least-privilege user per install


def new_password() -> str:
    return f'CeDa!{secrets.token_urlsafe(18)}7'


def main() -> int:
    if ENV.exists() or ACCOUNTS.exists():
        print('An installation already exists. No passwords or databases were overwritten.')
        print('Use your existing .env file, or create a separate fresh installation folder.')
        return 1
    host=input('MySQL host [127.0.0.1]: ').strip() or '127.0.0.1'
    try: port=int(input('MySQL port [3306]: ').strip() or '3306')
    except ValueError:
        print('Port must be a number.');return 1
    root_user=input('MySQL administrator [root]: ').strip() or 'root'
    root_pass=getpass('MySQL administrator password (hidden): ')
    try:
        connection=pymysql.connect(host=host,port=port,user=root_user,password=root_pass,
                                   charset='utf8mb4',autocommit=True,connect_timeout=5)
    except pymysql.MySQLError as exc:
        print(f'MySQL connection failed: {exc.args[0]}. Check the server and administrator account.')
        return 1
    app_password=secrets.token_urlsafe(24)
    with connection:
        with connection.cursor() as cursor:
            # A fresh installation must never overwrite an existing CEDA database.
            # Pick the next unused database name instead, preserving old data and users.
            database_name = None
            for suffix in range(1, 1000):
                candidate = DB if suffix == 1 else f'{DB}_{suffix}'
                cursor.execute('SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME = %s', (candidate,))
                if not cursor.fetchone():
                    database_name = candidate
                    break
            if database_name is None:
                print('No free CEDA database name found. Nothing was changed.')
                return 1
            if database_name != DB:
                print(f'Existing {DB} database preserved. New database: {database_name}')
            cursor.execute(f'CREATE DATABASE `{database_name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci')
            cursor.execute(f"CREATE USER '{APP_USER}'@'127.0.0.1' IDENTIFIED BY %s", (app_password,))
            cursor.execute(f"GRANT SELECT,INSERT,UPDATE,DELETE,CREATE,ALTER,INDEX,REFERENCES ON `{database_name}`.* TO '{APP_USER}'@'127.0.0.1'")
    secrets_by_role={role:new_password() for role in ('SUPER_ADMIN','ADMIN_1','ADMIN_2','ADMIN_3','ADMIN_4','EVALUATOR','ADJUDICATOR','AGENT','APPLICANT')}
    env_lines=[
        '# Local demonstration only. Never upload this file.',
        f'DATABASE_URL=mysql+pymysql://{APP_USER}:{quote(app_password,safe="")}@{host}:{port}/{database_name}?charset=utf8mb4',
        'APP_ENV=local',
        'APP_BASE_URL=http://127.0.0.1:8000',
        f'APP_SECRET={secrets.token_hex(32)}',
        'COOKIE_SECURE=false',
        'SMTP_HOST=', 'SMTP_PORT=587', 'SMTP_USERNAME=', 'SMTP_PASSWORD=',
        'SMTP_FROM=no-reply@example.invalid',
        'SMTP_SECURITY=starttls',
        'ENABLE_DOCS=false',
    ]
    for role,password in secrets_by_role.items():
        env_lines.extend([f'SEED_{role}_EMAIL={role.lower()}@example.invalid',f'SEED_{role}_PASSWORD={password}'])
    ENV.write_text('\n'.join(env_lines)+'\n',encoding='utf-8')
    ACCOUNTS.parent.mkdir(parents=True,exist_ok=True)
    ACCOUNTS.write_text('CEDA INNOVATE · INITIAL LOCAL DEMO ACCOUNTS\n'
                        'These credentials are generated for this installation only.\n'
                        'Every account must change its password at first sign-in.\n\n'
                        + ''.join(f'{r.title():14} {r.lower()}@example.invalid   {p}\n' for r,p in secrets_by_role.items()),
                        encoding='utf-8')
    try:
        os.chmod(ENV,0o600);os.chmod(ACCOUNTS,0o600)
    except OSError:pass
    print('Database and new application user created without touching previous databases.')
    print('Local .env and one-time credentials saved securely.')
    print(f'Credentials file: {ACCOUNTS}')
    print('NEXT: python -m scripts.seed  (using your .venv Python executable)')
    return 0

if __name__=='__main__':sys.exit(main())
