# Regression tests

Run from the project root after installing `requirements-dev.txt`:

```powershell
python -m pytest -q
```

- `test_complete_workflow.py`: stage validation, account security and workflow transitions.
- `test_corporate_features.py`: evaluator batch scoring, role management and account profiles.
- `test_portal_workflows.py`: verified registration, role-specific dashboards, FIFO chat, livestock-aware advice, authorised PDFs and the restored photo-free landing page.

Tests use an isolated temporary SQLite database, **not your MySQL database**. They validate logic, but do not certify production hosting, email delivery, third-party AI, browser rendering or live MySQL.
