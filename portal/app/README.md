# FastAPI application

- `main.py` — application startup, session/CSRF middleware, authentication, role-specific dashboard routing, workflow permissions, notifications and consultant queue.
- `corporate_routes.py` — editable profiles, private profile photos, evaluator scorecards, applicant invitation and Idea 360 research requests.
- `journey.py` — five-stage form definitions, strict validation and decimal-based financial calculations.
- `journey_routes.py` — stage-gated draft submission and read-only assessment pages.
- `idea360_adviser.py` — proposal-specific local guidance from user-written titles, problems, solutions and supporting fields.
- `model_adviser.py` — opt-in model provider adapter (OpenAI Responses or compatible endpoint). API keys stay server-side.
- `report_export.py` — authorisation-checked PDF report output, never stored in a publicly accessible directory.
- `models.py` — SQLAlchemy tables and database constraints.
- `security.py`, `services.py`, `configure.py`, `database.py` — authentication utilities, notifications/email, environment loading and database access.
- `knowledge/`, `templates/`, `static/` — curated local reference content, Jinja pages and client assets.

Keep secrets in the root `.env` file, not in source code. The documented application entry point is `app.main:app`.
