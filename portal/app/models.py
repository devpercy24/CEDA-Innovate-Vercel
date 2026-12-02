from datetime import datetime, timezone
from sqlalchemy import String, Text, Integer, DateTime, ForeignKey, Boolean, Float, UniqueConstraint, CheckConstraint, LargeBinary
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base

def now(): return datetime.now(timezone.utc).replace(tzinfo=None)
class User(Base):
    __tablename__='users'
    id: Mapped[int]=mapped_column(primary_key=True)
    first_name: Mapped[str]=mapped_column(String(100))
    last_name: Mapped[str]=mapped_column(String(100))
    email: Mapped[str]=mapped_column(String(254),unique=True,index=True)
    phone: Mapped[str]=mapped_column(String(32),default='')
    address: Mapped[str]=mapped_column(String(255),default='')
    avatar_key: Mapped[str]=mapped_column(String(80),default='')
    is_super_admin: Mapped[bool]=mapped_column(Boolean,default=False)
    password_hash: Mapped[str]=mapped_column(String(255))
    role: Mapped[str]=mapped_column(String(24),default='submitter',index=True)
    is_active: Mapped[bool]=mapped_column(Boolean,default=True)
    verified: Mapped[bool]=mapped_column(Boolean,default=False)
    force_password_change: Mapped[bool]=mapped_column(Boolean,default=False)
    created_at: Mapped[datetime]=mapped_column(DateTime,default=now)
    ideas: Mapped[list['Idea']]=relationship(back_populates='owner')
class Session(Base):
    __tablename__='sessions'
    id: Mapped[int]=mapped_column(primary_key=True)
    token_hash: Mapped[str]=mapped_column(String(64),unique=True,index=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id'),index=True)
    expires_at: Mapped[datetime]=mapped_column(DateTime)
    created_at: Mapped[datetime]=mapped_column(DateTime,default=now)
class AuthToken(Base):
    __tablename__='auth_tokens'
    id: Mapped[int]=mapped_column(primary_key=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id'),index=True)
    token_hash: Mapped[str]=mapped_column(String(64),unique=True)
    purpose: Mapped[str]=mapped_column(String(32))
    expires_at: Mapped[datetime]=mapped_column(DateTime)
    used_at: Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
class Idea(Base):
    __tablename__='ideas'
    id: Mapped[int]=mapped_column(primary_key=True)
    reference: Mapped[str]=mapped_column(String(32),unique=True,index=True)
    owner_id: Mapped[int]=mapped_column(ForeignKey('users.id'),index=True)
    title: Mapped[str]=mapped_column(String(200))
    summary: Mapped[str]=mapped_column(Text)
    problem: Mapped[str]=mapped_column(Text)
    solution: Mapped[str]=mapped_column(Text)
    impact: Mapped[str]=mapped_column(Text)
    status: Mapped[str]=mapped_column(String(32),default='submitted',index=True)
    version: Mapped[int]=mapped_column(Integer,default=1)
    created_at: Mapped[datetime]=mapped_column(DateTime,default=now)
    updated_at: Mapped[datetime]=mapped_column(DateTime,default=now,onupdate=now)
    owner: Mapped[User]=relationship(back_populates='ideas')
    files: Mapped[list['Attachment']]=relationship(back_populates='idea')
class Attachment(Base):
    __tablename__='attachments'
    id: Mapped[int]=mapped_column(primary_key=True)
    idea_id: Mapped[int]=mapped_column(ForeignKey('ideas.id'),index=True)
    uploader_id: Mapped[int]=mapped_column(ForeignKey('users.id'))
    filename: Mapped[str]=mapped_column(String(255))
    storage_key: Mapped[str]=mapped_column(String(80),unique=True)
    content_type: Mapped[str]=mapped_column(String(100))
    byte_size: Mapped[int]=mapped_column(Integer)
    idea: Mapped[Idea]=relationship(back_populates='files')
class Criterion(Base):
    __tablename__='criteria'
    __table_args__=(CheckConstraint('weight > 0 AND weight <= 100',name='ck_criterion_weight'),)
    id: Mapped[int]=mapped_column(primary_key=True)
    name: Mapped[str]=mapped_column(String(150),unique=True)
    weight: Mapped[float]=mapped_column(Float,default=1.0)
    is_active: Mapped[bool]=mapped_column(Boolean,default=True)
class Assignment(Base):
    __tablename__='assignments'
    __table_args__=(UniqueConstraint('idea_id','evaluator_id'),)
    id: Mapped[int]=mapped_column(primary_key=True)
    idea_id: Mapped[int]=mapped_column(ForeignKey('ideas.id'),index=True)
    evaluator_id: Mapped[int]=mapped_column(ForeignKey('users.id'),index=True)
    created_at: Mapped[datetime]=mapped_column(DateTime,default=now)
class Score(Base):
    __tablename__='scores'
    __table_args__=(UniqueConstraint('idea_id','evaluator_id','criterion_id'),CheckConstraint('value >= 0 AND value <= 10',name='ck_score_range'))
    id: Mapped[int]=mapped_column(primary_key=True)
    idea_id: Mapped[int]=mapped_column(ForeignKey('ideas.id'),index=True)
    evaluator_id: Mapped[int]=mapped_column(ForeignKey('users.id'),index=True)
    criterion_id: Mapped[int]=mapped_column(ForeignKey('criteria.id'))
    value: Mapped[int]=mapped_column(Integer)
    comment: Mapped[str]=mapped_column(Text,default='')
    created_at: Mapped[datetime]=mapped_column(DateTime,default=now)
class Feedback(Base):
    __tablename__='feedback'
    id: Mapped[int]=mapped_column(primary_key=True)
    idea_id: Mapped[int]=mapped_column(ForeignKey('ideas.id'),index=True)
    author_id: Mapped[int]=mapped_column(ForeignKey('users.id'))
    message: Mapped[str]=mapped_column(Text)
    created_at: Mapped[datetime]=mapped_column(DateTime,default=now)
class StatusEvent(Base):
    __tablename__='status_events'
    id: Mapped[int]=mapped_column(primary_key=True)
    idea_id: Mapped[int]=mapped_column(ForeignKey('ideas.id'),index=True)
    actor_id: Mapped[int]=mapped_column(ForeignKey('users.id'))
    from_status: Mapped[str]=mapped_column(String(32))
    to_status: Mapped[str]=mapped_column(String(32))
    note: Mapped[str]=mapped_column(Text,default='')
    created_at: Mapped[datetime]=mapped_column(DateTime,default=now)
class Notification(Base):
    __tablename__='notifications'
    id: Mapped[int]=mapped_column(primary_key=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id'),index=True)
    text: Mapped[str]=mapped_column(Text)
    link: Mapped[str]=mapped_column(String(255),default='/dashboard')
    read_at: Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    created_at: Mapped[datetime]=mapped_column(DateTime,default=now)
class Preference(Base):
    __tablename__='preferences'
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id'),primary_key=True)
    email_updates: Mapped[bool]=mapped_column(Boolean,default=True)
    sms_updates: Mapped[bool]=mapped_column(Boolean,default=False)
class Audit(Base):
    __tablename__='audits'
    id: Mapped[int]=mapped_column(primary_key=True)
    user_id: Mapped[int|None]=mapped_column(ForeignKey('users.id'),nullable=True,index=True)
    action: Mapped[str]=mapped_column(String(80),index=True)
    entity_type: Mapped[str]=mapped_column(String(50),default='')
    entity_id: Mapped[int|None]=mapped_column(Integer,nullable=True)
    details: Mapped[str]=mapped_column(Text,default='')
    created_at: Mapped[datetime]=mapped_column(DateTime,default=now)
class Content(Base):
    __tablename__='contents'
    id: Mapped[int]=mapped_column(primary_key=True)
    kind: Mapped[str]=mapped_column(String(30),default='faq')
    title: Mapped[str]=mapped_column(String(255))
    body: Mapped[str]=mapped_column(Text)
    published: Mapped[bool]=mapped_column(Boolean,default=True)
class ChatRoom(Base):
    __tablename__='chat_rooms'
    id: Mapped[int]=mapped_column(primary_key=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id'),index=True)
    agent_id: Mapped[int|None]=mapped_column(ForeignKey('users.id'),nullable=True)
    state: Mapped[str]=mapped_column(String(24),default='open')
    created_at: Mapped[datetime]=mapped_column(DateTime,default=now)
class ChatMessage(Base):
    __tablename__='chat_messages'
    id: Mapped[int]=mapped_column(primary_key=True)
    room_id: Mapped[int]=mapped_column(ForeignKey('chat_rooms.id'),index=True)
    sender_id: Mapped[int]=mapped_column(ForeignKey('users.id'))
    text: Mapped[str]=mapped_column(Text)
    created_at: Mapped[datetime]=mapped_column(DateTime,default=now)
class ChatNotice(Base):
    """Server-generated chat events, separate from messages sent by real users."""
    __tablename__='chat_notices'
    id: Mapped[int]=mapped_column(primary_key=True)
    room_id: Mapped[int]=mapped_column(ForeignKey('chat_rooms.id'),index=True)
    text: Mapped[str]=mapped_column(Text)
    created_at: Mapped[datetime]=mapped_column(DateTime,default=now)

class RateLimit(Base):
    __tablename__='rate_limits'
    id: Mapped[int]=mapped_column(primary_key=True)
    key: Mapped[str]=mapped_column(String(120),unique=True)
    count: Mapped[int]=mapped_column(Integer,default=0)
    window_start: Mapped[datetime]=mapped_column(DateTime,default=now)

class EvaluationReview(Base):
    """An evaluator's signed-off scorecard, separate from final adjudication."""
    __tablename__='evaluation_reviews'
    __table_args__=(UniqueConstraint('idea_id','evaluator_id'),)
    id: Mapped[int]=mapped_column(primary_key=True)
    idea_id: Mapped[int]=mapped_column(ForeignKey('ideas.id'),index=True)
    evaluator_id: Mapped[int]=mapped_column(ForeignKey('users.id'),index=True)
    recommendation: Mapped[str]=mapped_column(String(24))
    weighted_score: Mapped[float]=mapped_column(Float)
    notes: Mapped[str]=mapped_column(Text,default='')
    submitted_at: Mapped[datetime]=mapped_column(DateTime,default=now)

class IdeaClassification(Base):
    """Extra metadata stored separately, allowing upgrades without changing existing ideas."""
    __tablename__='idea_classifications'
    idea_id: Mapped[int]=mapped_column(ForeignKey('ideas.id'),primary_key=True)
    innovation_area: Mapped[str]=mapped_column(String(64),default='other')
    priority: Mapped[str]=mapped_column(String(12),default='normal')

class Idea360Profile(Base):
    """Per-idea interview state. Assessment is advisory, never an adjudication decision."""
    __tablename__='idea360_profiles'
    idea_id: Mapped[int]=mapped_column(ForeignKey('ideas.id'),primary_key=True)
    sector: Mapped[str]=mapped_column(String(40),default='other')
    revision: Mapped[int]=mapped_column(Integer,default=0)
    external_ai_consent: Mapped[bool]=mapped_column(Boolean,default=False)
    created_at: Mapped[datetime]=mapped_column(DateTime,default=now)
    updated_at: Mapped[datetime]=mapped_column(DateTime,default=now,onupdate=now)

class Idea360Answer(Base):
    __tablename__='idea360_answers'
    __table_args__=(UniqueConstraint('idea_id','question_key',name='uq_idea360_answer'),)
    id: Mapped[int]=mapped_column(primary_key=True)
    idea_id: Mapped[int]=mapped_column(ForeignKey('ideas.id'),index=True)
    question_key: Mapped[str]=mapped_column(String(60))
    answer: Mapped[str]=mapped_column(Text)
    updated_at: Mapped[datetime]=mapped_column(DateTime,default=now,onupdate=now)

class Idea360Snapshot(Base):
    __tablename__='idea360_snapshots'
    id: Mapped[int]=mapped_column(primary_key=True)
    idea_id: Mapped[int]=mapped_column(ForeignKey('ideas.id'),index=True)
    author_id: Mapped[int]=mapped_column(ForeignKey('users.id'))
    revision: Mapped[int]=mapped_column(Integer)
    idea_version: Mapped[int]=mapped_column(Integer)
    engine: Mapped[str]=mapped_column(String(30),default='evidence_rules')
    report_json: Mapped[str]=mapped_column(Text)
    created_at: Mapped[datetime]=mapped_column(DateTime,default=now)

class Idea360Research(Base):
    """Optional model-assisted proposal research, invoked only with applicant consent."""
    __tablename__='idea360_research'
    id: Mapped[int]=mapped_column(primary_key=True)
    idea_id: Mapped[int]=mapped_column(ForeignKey('ideas.id'),index=True)
    idea_version: Mapped[int]=mapped_column(Integer,default=1)
    requested_by: Mapped[int]=mapped_column(ForeignKey('users.id'))
    model_name: Mapped[str]=mapped_column(String(150))
    response_text: Mapped[str]=mapped_column(Text)
    created_at: Mapped[datetime]=mapped_column(DateTime,default=now)

class Idea360Note(Base):
    __tablename__='idea360_notes'
    id: Mapped[int]=mapped_column(primary_key=True)
    idea_id: Mapped[int]=mapped_column(ForeignKey('ideas.id'),index=True)
    author_id: Mapped[int]=mapped_column(ForeignKey('users.id'))
    level: Mapped[int]=mapped_column(Integer,default=1)
    visibility: Mapped[str]=mapped_column(String(12),default='applicant')
    message: Mapped[str]=mapped_column(Text)
    created_at: Mapped[datetime]=mapped_column(DateTime,default=now)

class Idea360Site(Base):
    """Applicant-rated candidate sites: scores are evidence requests, not verified GIS measurements."""
    __tablename__='idea360_sites'
    id: Mapped[int]=mapped_column(primary_key=True)
    idea_id: Mapped[int]=mapped_column(ForeignKey('ideas.id'),index=True)
    site_name: Mapped[str]=mapped_column(String(160))
    water_score: Mapped[int]=mapped_column(Integer)
    logistics_score: Mapped[int]=mapped_column(Integer)
    market_score: Mapped[int]=mapped_column(Integer)
    permissions_score: Mapped[int]=mapped_column(Integer)
    justification: Mapped[str]=mapped_column(Text,default='')
    created_at: Mapped[datetime]=mapped_column(DateTime,default=now)

class IdeaJourney(Base):
    """Authoritative sequential gate: draft -> 1..5 -> submitted."""
    __tablename__ = 'idea_journeys'
    idea_id: Mapped[int] = mapped_column(ForeignKey('ideas.id'), primary_key=True)
    current_step: Mapped[int] = mapped_column(Integer, default=1)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

class PortalAsset(Base):
    """Administrator-published reference documents (never applicant uploads)."""
    __tablename__ = 'portal_assets'
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(150))
    filename: Mapped[str] = mapped_column(String(255))
    storage_key: Mapped[str] = mapped_column(String(80),unique=True)
    byte_size: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime,default=now)


class AgentTask(Base):
    """Private staff dispatch, visible to creator, administrator and assigned agent."""
    __tablename__ = 'agent_tasks'
    id: Mapped[int] = mapped_column(primary_key=True)
    created_by: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    agent_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    subject: Mapped[str] = mapped_column(String(150))
    instructions: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(String(20), default='assigned')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)


class StoredFile(Base):
    """Persistent binary content for stateless deployments."""
    __tablename__ = 'stored_files'
    storage_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    payload: Mapped[bytes] = mapped_column(LargeBinary)
