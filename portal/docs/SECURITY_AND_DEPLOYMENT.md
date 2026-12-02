# Security, operations and production-readiness checklist

## Implemented local controls

- Dedicated MySQL application user; randomly generated installation password; root password never saved.
- SQLAlchemy prepared/bound statements with appropriate SQL data types and unique/foreign keys.
- PBKDF2-SHA256 with per-user salts and 600k iterations, minimum-length/complexity policy, session revocation on password reset.
- Signed CSRF double-submit token; SameSite cookie; HTTP-only session; 30-minute inactivity expiry on the server, backed by an active-user heartbeat; per-action role and object authorization.
- Per-account/IP rate limits for sensitive flows; server-side input checks, Decimal financial arithmetic.
- CSP, X-Frame-Options, no-sniff, referrer and permissions policy; XSS-safe escaping in Jinja and client `textContent`.
- Immutable-style status history and audit entries; file download permission checks; restricted file types and sizes.
- Sensitive local `.env`, account passwords, uploads and reset mail excluded from the distributed ZIP / Git.

## Before publishing a public URL

1. Run with `APP_ENV=production`, `COOKIE_SECURE=true` and a genuine TLS reverse proxy. Disable auto-reload and use a production ASGI runtime and appropriate process manager.
2. Test verified email through a secured SMTP provider; configure domain SPF/DKIM/DMARC and a working email service. Handle queuing/retries and delivery errors (current code sends synchronously).
3. Disable local outbox, remove demonstration accounts, seed fresh least-privilege administrators and require MFA for privileged staff.
4. Deploy to a supported cloud region with declared storage/hosting costs, HTTPS, uptime monitoring, separate read/write backup infrastructure, restore drills and log aggregation.
5. Implement Alembic migrations for schema upgrades. **`create_all` is for a fresh local demo, not ongoing production schema upgrades.**
6. Adopt encrypted at-rest file/object storage, malware scanning, content sanitization and signed object access. The local PDF magic check does not eliminate malicious PDF risk.
7. Add dedicated holiday calendars for consultant service hours; strengthen agent task/message analytics and notification retry queues.
8. Add SMS delivery if claiming SMS alerts; there is currently only an opt-in preference flag, not an SMS provider.
9. Conduct threat modelling, automated dependency scans, OWASP verification, integration/load tests, accessibility testing (including keyboard/focus), browser-device testing and manual penetration testing.
10. Review Botswana Data Protection Act, 2024 obligations, proper controller/processor terms, privacy notices, lawful basis, retention schedules, breach response, deletion/export workflows and cross-border data processing with counsel. The demo privacy/terms pages need approved legal content.
11. Decide official evaluator rubrics, score thresholds, conflicts of interest, appeals and final award authorization with CEDA before live use. This demonstration intentionally keeps final decisions human-controlled.
12. Include backups, rollback strategy and on-call procedures, incident response contacts and SLA targets before representing 24/7 availability.

## Risks/limitations in this version

- No model training is bundled. Optional third-party API requests occur only if explicitly configured and consented to. **Idea 360 is a transparent rules-and-evidence assistant, not a predictive scientific or financial model.** It does not obtain live location suitability, soil, weather, funding eligibility or market pricing.
- Financial calculations are illustrative; they exclude taxes, debt payments, cost of capital, inflation and actual quotations.
- Local mode writes verification and password-reset links into a private outbox when SMTP is unavailable. It does not bypass email verification. Configure real SMTP before public hosting.
- No real MySQL 26.10 test was possible in the packaging environment; all automated tests ran with disposable SQLite. Validate installation on the target Windows server.
- No third-party CEDA approval, official branding rights or acceptance should be inferred from this independent hackathon concept.
