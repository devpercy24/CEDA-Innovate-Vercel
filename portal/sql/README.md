# MySQL schema and Workbench tools

- `schema.sql`: MySQL/MariaDB DDL reference generated from `app/models.py`.
- `WORKBENCH_VERIFY.sql`: read-only checks for database tables and records.

For a fresh Windows install, use `INSTALL_WINDOWS.bat`: it creates `ceda_innovate_platform`, configures a new least-privilege application user and seeds demonstration accounts. **MySQL Workbench is a client, not the database server.**

Regenerate the schema reference from the project root with `python -m scripts.generate_schema`. `SQLAlchemy.create_all()` creates missing tables for a fresh deployment but is not a database migration framework. Back up databases and plan formal versioned migrations before modifying a live schema.
