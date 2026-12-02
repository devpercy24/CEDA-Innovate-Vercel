# CEDA Innovate portal — team integration

The existing **CEDA-Hackathon** repository contains the team's original project and UI/UX work. This contribution adds the runnable FastAPI application inside **`portal/`** without replacing any existing root files.

## For reviewers

- Application and interface: [`portal/app/`](portal/app/)
- Portal overview: [`portal/README.md`](portal/README.md)
- Windows setup for teammates: [`portal/TEAM_SETUP.md`](portal/TEAM_SETUP.md)
- Database: [`portal/sql/`](portal/sql/)
- Security and hosting: [`portal/docs/SECURITY_AND_DEPLOYMENT.md`](portal/docs/SECURITY_AND_DEPLOYMENT.md)
- Automated tests: [`portal/tests/`](portal/tests/)

## Run locally on Windows

1. Install Python 3.11+ and MySQL Server (or XAMPP MySQL).
2. Clone the team repository and switch to the branch containing `portal/`.
3. In PowerShell, run `cd portal` followed by `.\INSTALL_WINDOWS.bat` (or double-click it in Explorer).
4. Supply your *own local* MySQL administrator connection when prompted. The installer chooses an unused database name and does not overwrite existing databases.
5. Open `http://127.0.0.1:8000`. Get local testing credentials from `portal/instance/INITIAL_ACCOUNTS.txt` once installation completes.
6. For future starts, run `portal/START_WINDOWS.bat` from within the portal directory. Keep `.env`, generated accounts, uploaded files and database contents off GitHub.

For detailed instructions, see [`portal/TEAM_SETUP.md`](portal/TEAM_SETUP.md).

## Team workflow

Work on feature branches and open pull requests. Do not directly push to `main`, rewrite history, or replace the team's existing README/Figma documentation. CI for the portal is configured under `.github/workflows/ceda-portal-ci.yml`.

**GitHub is source hosting, not a running FastAPI + MySQL deployment.** Public deployment is a separate task.
