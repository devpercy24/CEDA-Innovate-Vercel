# Your own GitHub → Neon → Vercel

## 1. Publish a clean repository (Windows PowerShell)
Obtain permission from your hackathon team to publish the source and branding. No access to the original private repository is needed. Use a new empty repository on https://github.com/new. Suggested name: `CEDA-Innovate-Vercel`. If that already exists, choose another unused name. Select Public only with permission. Do not initialize README, license or gitignore. Extract this package and open PowerShell in its root (the folder containing `portal`).

```powershell
git init -b main
git add .
git status --short
git diff --cached --stat
git commit -m "Publish authorized CEDA Innovate demo with Vercel and Neon"
$repo = Read-Host "Paste your new empty GitHub repository HTTPS URL"
git remote add origin $repo
git push -u origin main
```

Before committing, inspect staged files. Never commit a real `.env`, keys, database exports, `instance`, `private_uploads`, credentials or deployment metadata. If Git asks for identity, set your GitHub-associated name and email via `git config user.name` and `git config user.email`. Authenticate in the GitHub browser prompt; never paste a token into a Git URL. No patch application or access to the original repository is necessary.

## 2. Neon (initialize once before Vercel)
1. Visit https://console.neon.tech/ and create a fresh Free project named `CEDA-Innovate`. Choose a nearby region. Keep the default database or create `ceda_innovate` if you prefer.
2. Open Connect, choose the database and role, switch connection pooling OFF and copy the full direct URL.
3. On GitHub, open your new repo, Code → Codespaces → Create codespace on main. In the Codespace terminal:

```bash
cd portal
python -m pip install -r requirements.txt
python -m scripts.init_neon --custom
```

Paste the direct URL at the hidden prompt. For each of the six demo accounts, enter a unique login email and strong password or press Enter for the suggested email and random password. Passwords must be 12–128 characters with upper/lowercase, digit and symbol. The installer refuses to reseed an existing account database. Credentials are private, stored in `instance/NEON_INITIAL_ACCOUNTS.txt`:

```bash
cat instance/NEON_INITIAL_ACCOUNTS.txt
python -c 'import secrets; print(secrets.token_hex(32))'
```

Default logins: `super.admin@example.invalid`, `admin@example.invalid`, `evaluator@example.invalid`, `adjudicator@example.invalid`, `agent@example.invalid`, `applicant@example.invalid`. To seed all four original administrators instead, add `--all-admins` on the initial setup command. Public applicants can register independently. Seed passwords are not Vercel environment variables; they are hashed in Neon.

Save credentials and the generated app secret in your private password manager. Initial logins require password change. Share only the relevant accounts privately; don't share super-admin with judges by default. If using Windows instead of Codespaces, from the portal folder use `py -m pip install -r requirements.txt`, `py -m scripts.init_neon --custom`, `Get-Content instance/NEON_INITIAL_ACCOUNTS.txt`, and `py -c "import secrets; print(secrets.token_hex(32))"`.

## 3. Deploy on Vercel
Visit https://vercel.com/new, sign in with your GitHub, import the new repo, set Framework Preset FastAPI and Root Directory `portal`. Leave build/output overrides unset. Choose the production project name. In Environment Variables add the following (Production only):

| Name | Value |
|---|---|
| DATABASE_URL | Neon full connection URL with pooling ON |
| APP_SECRET | The generated 64-character secret |
| APP_ENV | production |
| COOKIE_SECURE | true |
| ENABLE_DOCS | false |
| APP_BASE_URL | HTTPS production URL, e.g. https://ceda-innovate.vercel.app (replace with actual assigned domain) |

Deploy. If the assigned domain differs, update `APP_BASE_URL` and redeploy. Use the Vercel production URL for judges. No Codespace process or cron ping is needed after deployment. Keep preview database isolated; don't attach the production DB to preview branches.

Check `/health`, login, password change, registration, applicant submission, staff workflows, notifications, uploads, and reports before sharing the link. SMTP-dependent reset/invite/email delivery needs separate setup. The code package cannot contain the old Codespace database or credentials: this creates a fresh database. Vercel uploads are limited to 4 MB and database-backed, unlike the local 5 MiB limit. Free hosting has quotas, cold starts and plan eligibility constraints. See `portal/VERCEL_NEON_SETUP.md`.

## 4. Later updates
Push commits to your own `main` and Vercel will rebuild if the Git integration is connected. Don't rerun the seed script or reset the Neon database for code-only changes. For schema changes use reviewed migrations and backups.
