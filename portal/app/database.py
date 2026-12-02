import os
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool
from sqlalchemy.orm import sessionmaker, DeclarativeBase

DATABASE_URL = os.getenv('DATABASE_URL')
if not DATABASE_URL:
    raise RuntimeError('Missing DATABASE_URL. Run scripts/setup_local.py to create the local database and .env first.')
if DATABASE_URL.startswith(('postgres://', 'postgresql://')):
    DATABASE_URL = 'postgresql+psycopg://' + DATABASE_URL.split('://', 1)[1]
connect_args = {'check_same_thread': False} if DATABASE_URL.startswith('sqlite') else {}
engine_options = {}
if DATABASE_URL.startswith('postgresql+'):
    engine_options['poolclass'] = NullPool
    if DATABASE_URL.startswith('postgresql+psycopg://'):
        connect_args.update(prepare_threshold=None, connect_timeout=15)
engine = create_engine(DATABASE_URL, pool_pre_ping=True, connect_args=connect_args, **engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
class Base(DeclarativeBase):
    pass
