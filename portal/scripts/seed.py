"""Idempotent demo seed. Passwords come only from the generated private .env file."""
import os
from sqlalchemy import select
from app import configure  # noqa: F401
from app.database import Base, engine, SessionLocal
from app.models import User, Criterion, Content, Preference
from app.security import hash_password, validate_password


def main():
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        accounts=[('SUPER_ADMIN','admin','Super','Administrator',True)]
        accounts += [(f'ADMIN_{i}','admin',f'Administrator {i}','CEDA',False) for i in range(1,5)]
        accounts += [(r,r.lower() if r!='APPLICANT' else 'submitter',r.title(),'Demo',False)
                     for r in ('EVALUATOR','ADJUDICATOR','AGENT','APPLICANT')]
        for env_role,role,first,last,super_admin in accounts:
            email=os.getenv(f'SEED_{env_role}_EMAIL',env_role.lower()+'@example.invalid').lower()
            password=os.getenv(f'SEED_{env_role}_PASSWORD','')
            if not password:
                print(f'SKIP {env_role}: no password configured');continue
            validate_password(password)
            if db.scalar(select(User.id).where(User.email==email)):
                print(f'EXISTS {env_role} {email} (existing password unchanged)')
                continue
            new=User(first_name=first,last_name=last,email=email,
                     password_hash=hash_password(password),role=role,
                     verified=True,force_password_change=True,
                     is_super_admin=super_admin)
            db.add(new);db.flush();db.add(Preference(user_id=new.id))
            print(f'CREATED {env_role} {email} (change password on first login)')
        for name,weight in [('Strategic alignment',25),('Originality',25),('Feasibility',25),('Expected impact',25)]:
            if not db.scalar(select(Criterion.id).where(Criterion.name==name)):
                db.add(Criterion(name=name,weight=weight))
        faqs=[
            ('How do I submit an idea?','Sign in, select Start an idea, complete Idea 360 in order and submit from the final stage.'),
            ('How do I track progress?','Open My ideas in your applicant workspace. Status changes appear in notifications.'),
            ('Can I respond to feedback?','Yes. Open the submission and use Revise and resubmit when requested.'),
            ('When is consultant chat available?','Consultant chat is available on working weekdays from 09:00 to 16:00 Botswana time.'),
            ('Are Idea 360 figures official forecasts?','No. They are based on the applicant’s assumptions. Verify quotations, customer demand and permits independently.'),
        ]
        for title,body in faqs:
            if not db.scalar(select(Content.id).where(Content.title==title)):
                db.add(Content(kind='faq',title=title,body=body))
        db.commit()
    print('Demo roles, evaluation criteria and help content are ready.')

if __name__=='__main__':main()
