# Operations: Windows and MySQL

## Fresh installation (no upgrade)

1. Install Python 3.11+ and a running **MySQL Server** (XAMPP MariaDB or MySQL Server). MySQL Workbench is optional administration software.
2. Extract the project to a fresh folder. Do not copy an old `.env` into it.
3. Double-click `INSTALL_WINDOWS.bat`; enter your MySQL administrator details when asked.
4. The installer creates a new `ceda_innovate_platform` database with a generated app-specific database username and password. It stops instead of overwriting an existing database.
5. Read `instance/INITIAL_ACCOUNTS.txt` (private) for the one-time super-admin, four admin, evaluator, adjudicator, consultant and applicant test logins. Password changes are required at first sign-in.
6. Open `http://127.0.0.1:8000`. On later sessions start MySQL, then double-click `START_WINDOWS.bat`. Press Ctrl+C to stop FastAPI.

**Existing V3/V4 installations remain separate.** This distribution is not an in-place updater. Never delete old databases to complete a fresh installation.

## Applicant email verification and password recovery

Register as an applicant, then check the verification message. Without SMTP credentials and with `APP_ENV=local`, the service saves a verification link under `instance/mail_outbox/`; it does not send real email. Follow the local link to verify ownership of the address before signing in. Password-reset emails use the same transport.

To send real emails, provide the values below in the private `.env`, using credentials for a verified sender. Restart the server after changes:

```dotenv
SMTP_HOST=smtp.your-provider.example
SMTP_PORT=587
SMTP_SECURITY=starttls
SMTP_FROM=no-reply@your-domain.example
SMTP_USERNAME=YOUR_SMTP_USERNAME
SMTP_PASSWORD=YOUR_PRIVATE_SMTP_PASSWORD
APP_BASE_URL=https://your-real-domain.example
```

Run `python -m scripts.check_email_delivery` to send a test email. Provider acceptance does not guarantee inbox delivery; check spam and SPF/DKIM/DMARC. Do not claim email is live unless it was tested.

## Chat support

Applicants can join a FIFO waiting queue, see their place and receive automatic notices for common questions. During 09:00–16:00 CAT on weekdays, an authenticated consultant can claim the next waiting case, reply and close it. Human chat is not staffed automatically. Review and configure holiday policy before deployment.

## Security and maintenance

- All real `.env`, initial credentials, private uploads, user photos, local email outbox and logs are ignored by Git.
- Run `python -m scripts.verify_installation` after installation to check the MySQL schema and user counts.
- For automated code tests: `python -m pip install -r requirements-dev.txt`, then `python -m pytest -q`. Those tests use SQLite, not your MySQL data.
- Use MySQL Workbench **Server → Data Export** for backups and test database restoration regularly.
- Review `instance/logs/` when an internal operation fails; never expose tracebacks to public users.
- For public hosting: HTTPS + `COOKIE_SECURE=true`, managed process supervision, privileged-user MFA, SMTP, malware scanning, monitoring, backups, compliance review, production-ready schema migrations and penetration testing.
- The Windows launchers bind FastAPI to `127.0.0.1` for local testing. They do **not** make the service publicly accessible or provide 24/7 uptime.
