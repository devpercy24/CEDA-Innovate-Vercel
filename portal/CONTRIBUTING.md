# Team contribution guide

The `main` branch should contain review-ready code. Keep proposed changes focused, use descriptive commit messages and submit a pull request for review.

1. Check `docs/ARCHITECTURE.md` and `docs/ROLE_MATRIX.md` before changing routes, roles or workflow transitions.
2. Never commit `.env`, production records, tokens, user documents or `instance/` data. Use `.env.example` only as a reference.
3. Preserve the five-stage Idea 360 order and independent human adjudication. Changes to database models require explicit migration planning.
4. Run `python -m pytest -q` and check the relevant pages on both mobile and desktop. Add tests for any new permission or state transition.
5. Keep third-party services disabled until credentials, privacy disclosures and deployment approval are in place.

No licence or public-use grant is implied by this repository. Confirm project ownership and hackathon confidentiality terms before opening access.
