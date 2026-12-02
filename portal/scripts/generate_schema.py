"""Generate explicit MariaDB-compatible SQL DDL from the SQLAlchemy model definitions."""
import os
os.environ.setdefault('DATABASE_URL', 'sqlite://')  # DDL generation does not connect to user MySQL
from sqlalchemy.schema import CreateTable, CreateIndex
from sqlalchemy.dialects import mysql
from app.database import Base
from app import models
from pathlib import Path
sql=['-- CEDA Innovate Corporate schema; generated from app/models.py\n','CREATE DATABASE IF NOT EXISTS `ceda_innovate_platform` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;\n','USE `ceda_innovate_platform`;\n']
for t in Base.metadata.sorted_tables:
    sql.append(str(CreateTable(t).compile(dialect=mysql.dialect()))+';\n')
    for index in t.indexes:sql.append(str(CreateIndex(index).compile(dialect=mysql.dialect()))+';\n')
Path('sql/schema.sql').write_text('\n'.join(sql),encoding='utf-8')
print('Generated',len(Base.metadata.tables),'tables')
