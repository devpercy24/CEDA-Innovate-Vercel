# CEDA Innovate

**Innovation submission, evaluation and adjudication portal**  
FastAPI · Python · MySQL Server · responsive HTML/CSS/JavaScript

CEDA Innovate provides applicant registration and email verification, the five-stage **Idea 360** journey, document uploads, multi-evaluator scoring, feedback, adjudication, a consultant queue and audit-backed reporting. The existing warm CEDA colour palette, font treatment, logo and **original photo-free landing layout** are retained.

## Quick start — fresh installation on Windows

**Prerequisites:** Windows 10/11, Python 3.11+, MySQL Server or XAMPP MariaDB running and an administrator login. MySQL Workbench is a graphical database client; it is not the server. Internet is required on first install to download Python dependencies.

1. Extract the ZIP into a new directory.
2. Start MySQL Server.
3. Double-click **`INSTALL_WINDOWS.bat`**. When asked, enter your MySQL administrator credentials.
4. The installer creates a separate `ceda_innovate_platform` database (or `ceda_innovate_platform_2`, `_3`, etc., when that name is already taken), writes a private `.env`, generates unique login passwords and verifies the schema. Existing databases are never overwritten.
5. Once FastAPI starts, open **http://127.0.0.1:8000**.
6. Open **`instance/INITIAL_ACCOUNTS.txt`** on your computer to get the initial credentials. Sign in as super administrator and change the temporary password.
7. Later, start MySQL and run **`START_WINDOWS.bat`**.

This is a standalone install; **it does not upgrade or replace V3/V4 installations**. Back up any previous data separately before moving to a new database.

## Role workspaces

| Role | Primary responsibilities |
|---|---|
| Applicant | Verify account, develop an Idea 360 proposal, submit, respond to feedback, download assessment and contact support |
| Evaluator | Review assigned proposals, complete one weighted scorecard, provide evidence and submit an assessment |
| Adjudicator | Review completed scores, decide on approval/rejection and record awards in the correct stage |
| Administrator | Manage workflow queues, assign evaluators, publish forms/FAQ content and monitor operations |
| Super administrator | Supervise staff accounts, assign roles, manage access and review audit history |
| Consultant | Serve queued chats, send responses and close support cases |

Role checks, ownership and stage transitions are enforced by the backend; hiding a button alone never grants or removes permissions.

**Access management:** the super administrator uses a searchable directory and visual role selection with a confirmation step. **Notifications:** unread messages display a red badge until explicitly read or opened. Read state persists in MySQL across sessions. See [`docs/NOTIFICATIONS_AND_ACCESS.md`](docs/NOTIFICATIONS_AND_ACCESS.md).

### Staff dashboard rules

The staff dashboards use the portal's existing application, assignment, scorecard and decision records. The dashboard update requires no database schema changes when applied to the stable release.

- **Admin overview:** The queue uses calendar-day planning targets of 3 days for assignment, 10 for evaluation, 7 for applicant responses and 5 for adjudication. Stage age starts at the latest matching status event, or the last update for legacy records. An admin can send an audited reminder to pending verified evaluators once per case every 24 hours after the evaluation target is reached.
- **Evaluator dashboard:** The review target starts when the evaluator is assigned or the current review stage begins, whichever comes later. A case awaiting applicant feedback pauses the due-date display. Panel comparisons use submitted scorecards, and workload uses a planning capacity of 15 open reviews per evaluator.
- **Adjudicator dashboard:** The shortlist ranks candidates by their average submitted weighted score. Cases with split recommendations or a score spread of 2 or more points are flagged for discussion and excluded from the shortlist. Final decisions are recorded individually on each case.

## Folder structure

```text
CEDA_Innovate/
├── app/                        FastAPI routes, business logic and SQLAlchemy models
│   ├── knowledge/              Curated local Idea 360 reference playbooks
│   ├── static/                 CSS, JavaScript, icons and existing CEDA logo
│   └── templates/              Public, account and role-specific HTML templates
├── scripts/                    Install, database verification and SMTP maintenance tools
├── sql/                        Schema reference and MySQL Workbench checks
├── tests/                      Isolated automated regression tests
├── docs/                       Architecture, operations, deployment and requirements
├── .github/workflows/          Continuous integration checks
├── .env.example                Configuration example — no working secrets
├── .gitignore                  Excludes local credentials, uploads and user data
├── .gitattributes              Consistent cross-platform line endings
├── requirements.txt            Runtime dependencies
├── requirements-dev.txt        Test dependencies
├── INSTALL_WINDOWS.bat         One-time local install and launch
├── START_WINDOWS.bat           Subsequent local starts
├── TEAM_SETUP.md               Teammate onboarding and local install
├── CHANGELOG.md                Release notes
└── README.md                   Entry point and project overview
```

See the per-folder README files and [`docs/README.md`](docs/README.md) for module descriptions.

**For teammates setting up their own PCs:** start with [`TEAM_SETUP.md`](TEAM_SETUP.md). It covers cloning, local MySQL installation, credentials, role testing and updating the repository.

## Important configuration

- **Email verification:** Every new applicant must verify ownership of the email address. In local mode, without SMTP, the verification link is saved privately in `instance/mail_outbox/` rather than actually delivered. For real delivery see [`docs/OPERATIONS.md`](docs/OPERATIONS.md).
- **Idea 360:** Locally generated guidance uses the applicant's actual problem, proposal and assumptions. Optional advanced suggestions can use a configured OpenAI-compatible model **after applicant consent**, as documented in [`docs/IDEA360_AI.md`](docs/IDEA360_AI.md). No foundation model or worldwide dataset is shipped.
- **Files and PDF:** Applicant attachments remain outside public static files. PDF reports are generated on demand for permitted users.
- **Security:** Session cookies, CSRF, input checks, audit records, file-access controls, password changes and reset links are included. Read [`docs/SECURITY_AND_DEPLOYMENT.md`](docs/SECURITY_AND_DEPLOYMENT.md) before public hosting.

## Developer setup

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m scripts.setup_local
.\.venv\Scripts\python.exe -m scripts.seed
.\.venv\Scripts\python.exe -m scripts.verify_installation
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

For tests: `python -m pytest -q`. Automated tests use disposable SQLite databases and will not touch your real MySQL instance. For a real integration test use the fresh installation against your own MySQL Server.

## GitHub

The project is organised for Git with no passwords or user uploads inside the ZIP. Follow [`docs/GITHUB.md`](docs/GITHUB.md) for the `git init`, commit, remote and push commands, plus publication and confidentiality considerations.

## Deployment status

The application has runnable local components and automated tests. A new deployment is **not automatically a production-certified, continuously available public service**: real SMTP, AI provider credentials (if desired), HTTPS, privileged-user MFA, backups, monitoring, verified legal text, independent security testing and hosting need operator configuration and acceptance. See the requirements matrix and deployment checklist in `docs/`.
