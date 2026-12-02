# CEDA Innovate — Vercel / Neon deployment

Source: main branch archive commit df8a40817965116ab794553a678932e260509bff. The application, routes, dashboards and registration behaviour are preserved. This setup is intended for an authorised, non-commercial evaluation/demo, not production CEDA applicant data.

## 1. Neon
Create a new project at https://console.neon.tech/ (choose a nearby region available on your plan). In Connect, choose the database and owner role; turn pooling OFF and copy the direct connection URL. Do not send it in chat or commit it. From `portal/` run:

```bash
python -m pip install -r requirements.txt
python -m scripts.init_neon --custom
```

Paste the direct URL at the hidden prompt. For each account, enter a custom email and password or press Enter to accept the defaults (random unique password). The script creates the SQLAlchemy schema and six demo accounts (one per role; use `--all-admins` at initialization to retain all four original admin accounts), criteria and FAQ content. It refuses to overwrite existing accounts. Credentials are stored privately in `portal/instance/NEON_INITIAL_ACCOUNTS.txt` (gitignored); first login forces a password change. Do not share super-admin credentials with general reviewers. Registration does not require email verification in this source version.

Create an application secret with `python -c "import secrets; print(secrets.token_hex(32))"`. Keep it private.

## 2. Vercel
Use your own standalone repository, after obtaining team permission to republish their code and branding. See the root `PUBLISH_TO_GITHUB.md` for the fresh-repository workflow. The original private repository is not needed. Hobby is for eligible non-commercial personal projects.
In https://vercel.com/new import the repository, select FastAPI, Root Directory `portal` (if importing the entire repo), default build settings. Set these Production environment variables:

| Key | Value |
|---|---|
| DATABASE_URL | Neon **pooled** connection URL (pooling ON, TLS enabled) |
| APP_SECRET | your generated secret |
| APP_ENV | production |
| COOKIE_SECURE | true |
| ENABLE_DOCS | false |
| APP_BASE_URL | https://your-production-domain.vercel.app (set actual domain after first deployment and redeploy) |

Vercel supplies `VERCEL=1` automatically. Do not disable system environment variables. Use a separate Neon database for previews if enabling them. No SMTP configuration is needed for ordinary registration; forgot-password, email notifications and invitations require a working SMTP provider (set SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD, SMTP_FROM, SMTP_SECURITY per provider). Optional external Idea 360 research requires its existing provider configuration; rule-based guidance works without API keys. Do not set APP_ENV=local in Vercel.

Deploy and check `/`, `/static/style.css`, `/health`, registration, each demo role, Idea 360, review workflow, upload/download, avatar and report exports. Disable deployment protection for the production evaluation link if necessary. Never publish the credential file or a `.env`.

## 3. Differences and limits
- Vercel's filesystem is read-only/ephemeral. Cloud uploads (including avatars and admin PDFs) are stored as binary rows in Neon, under existing access controls. Document limit on Vercel is 4,000,000 bytes (4 MB), to stay below the default 4.5 MB function request/response limit; local remains 5 MiB. Avatar limit remains 2 MB. Large generated reports may also hit the platform response limit.
- Database setup is explicit before deployment. No schema creation in Vercel cold starts. Local MySQL/SQLite and the existing uvicorn command still work; local filesystem storage is unchanged. Use `CEDA_STORAGE=database` to test the database storage mode locally.
- No live Codespace data or credentials are in this archive. This initializes a fresh database, not a migration of existing accounts, applications or files. If those are needed, export the old database and uploads privately before shutdown; do not blindly run the seed on a populated database.
- Neon and Vercel free-tier quotas apply; a cold start can add latency. No 24/7 uptime guarantee. Keep real applicant data out of this public demo unless authorised and appropriate production safeguards are in place.
