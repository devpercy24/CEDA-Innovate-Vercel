# Team setup — CEDA Innovate

Follow these steps on **each developer's own Windows PC**. Each local installation has its **own MySQL database**. Do not copy credentials or the local database from another teammate.

## What you need

- Windows 10 or 11, Python 3.11 or later (`py --version`), Git and an internet connection for first-time dependency installation.
- **MySQL Server** (or XAMPP MariaDB) running on your computer. MySQL Workbench is only the database client.
- Access to the authorized standalone GitHub repository.

## First-time installation

1. Open PowerShell and clone the repository:

   ```powershell
   git clone https://github.com/devpercy24/CEDA-Innovate-Vercel.git
   cd CEDA-Innovate-Vercel
   cd portal
   ```

   Use the actual URL of your new repository if its name differs. Run all installation commands from the `portal` folder.
2. Start MySQL Server. If using XAMPP, start **MySQL** in the XAMPP Control Panel; avoid starting a second MySQL server on the same port.
3. Run `INSTALL_WINDOWS.bat`. It creates `.venv`, installs packages, asks for your MySQL administrator connection and creates a fresh database called `ceda_innovate_platform` (or the next unused suffix such as `_2`).
4. When the server starts, open `http://127.0.0.1:8000` in your browser.
5. Find your temporary local credentials in `instance/INITIAL_ACCOUNTS.txt`. These are private, unique to **your** installation. Change your password at first sign-in.
6. For later starts, first start MySQL and then double-click `START_WINDOWS.bat`.

**Installation refuses to overwrite an existing `ceda_innovate_platform` (or the next unused suffix such as `_2`) database.** Back up an old local installation before changing or removing it. Do not delete a team member's data or `.env` to fix installation errors.

## Test the team's core workflow

1. Sign in as the **super administrator** and go to **Administration → Accounts**. Search a person, select **Manage**, choose a responsibility card, **Review role change**, then confirm. Only the super administrator can promote staff accounts.
2. Sign in as an **applicant** and submit an Idea 360 proposal through all five stages. Staff dashboards do not provide the applicant submission workflow.
3. Sign in as an **evaluator** to score an assigned idea; use the adjudicator account for final decisions.
4. Check the **red notification badge** and open a notification. It becomes read, and should **not** be counted as new after signing out and signing in again. Opening the notifications page alone does not mark items read. **Mark all as read** is also available.
5. If email SMTP is not configured, local verification and reset messages are saved to `instance/mail_outbox/`. Configure SMTP separately to send real email.

## Update and contribute

```powershell
git status
git pull --ff-only
# Reinstall packages if requirements.txt changes:
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
# Run the isolated tests (after installing requirements-dev.txt):
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

Make your code changes on a branch, run tests and create a pull request. `git status` must **never** show `.env`, `instance/`, `private_uploads/`, saved account passwords, uploaded PDF documents or `.venv/` as staged files. These remain private to each machine through `.gitignore`.

## Useful project files

- [`README.md`](README.md): complete overview and initial install
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md): application layout and database
- [`docs/NOTIFICATIONS_AND_ACCESS.md`](docs/NOTIFICATIONS_AND_ACCESS.md): account-management and notification states
- [`docs/GITHUB.md`](docs/GITHUB.md): publish and team access
- [`docs/OPERATIONS.md`](docs/OPERATIONS.md): email and operational configuration
- [`docs/SECURITY_AND_DEPLOYMENT.md`](docs/SECURITY_AND_DEPLOYMENT.md): production prerequisites

**Local install is not public deployment.** Separate SMTP, domain/HTTPS, backups, secrets management and production security review remain necessary before handling real citizen information.
