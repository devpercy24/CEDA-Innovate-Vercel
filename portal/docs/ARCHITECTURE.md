# CEDA Innovate — Architecture

## Request and application flow

```text
Browser / Mobile Browser
    ├── HTML + CSS + browser JavaScript (Jinja SSR)
    └── HTTPS (production) → FastAPI app.main
          ├── Session + CSRF + RBAC validation
          ├── Registration → signed verification email → login
          ├── Applicant Idea 360 stages 1→2→3→4→5
          │     ├── Validated proposals + applicant evidence → MySQL
          │     ├── Evidence-based local adviser → JSON snapshot
          │     ├── Optional consent → OpenAI Responses / model provider
          │     └── PDF report (authorised server generation)
          ├── Admin → evaluator team assignment
          │     → evaluator scorecard → adjudicator decision
          └── Applicant support → FIFO waiting queue → consultant → closed
                 └── server-generated queue and FAQ notices
MySQL Server (Workbench is the administration client)
Private upload filesystem: stored under private_uploads (not a public static path)
Private local mail outbox: instance/mail_outbox when APP_ENV=local without SMTP
```

## Trust boundaries

The UI controls are convenience, not authorisation. Every protected page and POST action enforces its role server-side. Applicant drafts are private. Evaluators need explicit assignment. Adjudicators act on completed reviews; administrators coordinate cases without overriding decisions. Role changes are limited to the super administrator and logged. User sessions are HttpOnly with thirty minutes of inactivity. A signed CSRF cookie plus matching header is required for state-changing browser requests.

## Database and deployment

SQLAlchemy models define a MySQL-friendly schema with user roles, idea answers, assessment snapshots, scorecards, agent messages, automated chat notices, audit rows and notifications. This release creates missing tables on startup but does **not** automatically migrate changed existing columns. This release is a fresh installation and does not import or upgrade an earlier project database.

A Windows desktop/Workbench server is suitable for a protected demonstration, not an audited 24/7 hosting solution. Public hosting additionally requires domain-validated TLS, backups, database grants, SMTP, a monitored process manager, controlled secrets, log rotation, penetration testing and a data-protection review.
