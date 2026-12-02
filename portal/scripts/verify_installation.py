"""Read-only verification of expected tables and demo accounts."""
from sqlalchemy import inspect,select,func
from app import configure  # noqa: F401
from app.database import engine,SessionLocal
from app.models import User,Idea

required={'users','ideas','idea_journeys','idea360_answers','idea360_profiles',
          'idea360_snapshots','idea360_notes','evaluation_reviews','assignments',
          'scores','criteria','notifications','status_events','audits','agent_tasks','idea360_research','chat_rooms','chat_messages','chat_notices'}
with engine.connect() as conn:
    actual=set(inspect(conn).get_table_names())
    missing=required-actual
    print('Database:',conn.engine.url.database,'Tables:',len(actual))
    if missing:raise SystemExit('Missing tables: '+', '.join(sorted(missing)))
with SessionLocal() as db:
    for role,count in db.execute(select(User.role,func.count()).group_by(User.role)).all():
        print(role,count)
    super_count=db.scalar(select(func.count()).select_from(User).where(User.is_super_admin.is_(True)))
    print('Super administrators:',super_count)
    print('Submitted ideas:',db.scalar(select(func.count()).select_from(Idea).where(Idea.status!='draft')))
print('Installation schema OK.')
