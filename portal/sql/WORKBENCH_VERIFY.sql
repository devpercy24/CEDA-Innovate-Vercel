-- CEDA INNOVATE FINAL: run these checks AFTER scripts/setup_local.py, seeding and first app startup.
-- They do not change any data.
USE `ceda_innovate_platform`;
SELECT DATABASE() AS active_schema, VERSION() AS mysql_version;
SHOW TABLES;
SELECT id, email, role, verified, force_password_change FROM users ORDER BY id;
SELECT id, reference, title, status, version FROM ideas ORDER BY id DESC;
SELECT status, COUNT(*) AS total FROM ideas GROUP BY status;
SELECT COUNT(*) AS assessment_answers FROM idea360_answers;
SELECT COUNT(*) AS audit_events FROM audits;
-- To check whether the application user has appropriate permissions:
-- The database application user is generated with a unique name for each installation.
-- See the DATABASE_URL username in your private .env to check grants.
