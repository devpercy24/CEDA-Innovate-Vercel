# Maintenance and installation utilities

Run all commands from the repository root, with the virtual environment active:

- `python -m scripts.setup_local` — creates one fresh MySQL database and a private `.env`. Refuses to overwrite existing installs.
- `python -m scripts.seed` — creates fresh staff/applicant demo accounts and baseline score criteria. Never use demo identities in a public deployment.
- `python -m scripts.verify_installation` — checks expected MySQL tables and seeded roles.
- `python -m scripts.check_email_delivery` — sends one real SMTP test message after you configure valid credentials.
- `python -m scripts.generate_schema` — regenerates `sql/schema.sql` from the SQLAlchemy models.

These tools are not web-facing routes. For a standard Windows setup use `INSTALL_WINDOWS.bat`.
