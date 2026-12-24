import logging
import os
import shutil
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

from .config import settings

if settings.database_url.startswith("sqlite:///./"):
    os.makedirs(os.path.dirname(settings.database_url.replace("sqlite:///", "")), exist_ok=True)

engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False} if settings.database_url.startswith("sqlite") else {},
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    filename: Mapped[str] = mapped_column(String(255))
    category: Mapped[str] = mapped_column(String(64), default="general")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    # metadata filled by the folder importer (all optional: older documents have none)
    filiere: Mapped[str | None] = mapped_column(String(32), nullable=True)
    semester: Mapped[str | None] = mapped_column(String(8), nullable=True)
    module: Mapped[str | None] = mapped_column(String(128), nullable=True)
    doc_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    original_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    pages: Mapped[int | None] = mapped_column(Integer, nullable=True)
    file_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)  # sha256 of the bytes
    text_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)  # sha256 of the normalized text
    chunks: Mapped[list["Chunk"]] = relationship(back_populates="document", cascade="all, delete-orphan")


class Chunk(Base):
    __tablename__ = "chunks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list] = mapped_column(JSON)
    document: Mapped[Document] = relationship(back_populates="chunks")


class Ticket(Base):
    __tablename__ = "tickets"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_name: Mapped[str] = mapped_column(String(128))
    student_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    subject: Mapped[str] = mapped_column(String(255))
    question: Mapped[str] = mapped_column(Text)
    ai_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(64), default="general")
    priority: Mapped[str] = mapped_column(String(16), default="normal")  # low|normal|high
    status: Mapped[str] = mapped_column(String(16), default="open")  # open|in_progress|resolved|closed
    staff_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Assessment(Base):
    """One run of the adaptive level test for one student and one subject."""
    __tablename__ = "assessments"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)  # random, so results are not guessable
    student_name: Mapped[str] = mapped_column(String(128))
    student_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    subject: Mapped[str] = mapped_column(String(32))
    difficulty: Mapped[int] = mapped_column(Integer, default=2)  # difficulty of the next question (1-3)
    answers: Mapped[list] = mapped_column(JSON, default=list)  # [{qid, choice, correct}]
    current_qid: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="in_progress")  # in_progress | done
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 0-100
    level: Mapped[str | None] = mapped_column(String(32), nullable=True)
    topic_scores: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    plan: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ChatLog(Base):
    """Every question asked to the chat, for the admin statistics (no student identity stored)."""
    __tablename__ = "chat_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    question: Mapped[str] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(16), default="francais")
    confident: Mapped[bool] = mapped_column(Boolean, default=False)
    top_document: Mapped[str | None] = mapped_column(String(255), nullable=True)
    top_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    top_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)            # to review a 👎 answer
    rating: Mapped[int | None] = mapped_column(Integer, nullable=True)         # 1 = 👍, -1 = 👎 (app/feedback.py)
    comment: Mapped[str | None] = mapped_column(String(500), nullable=True)    # what was wrong, from the student
    reviewed: Mapped[bool | None] = mapped_column(Boolean, default=False)      # handled in Admin → À améliorer


class LoginCode(Base):
    """One-time sign-in code sent by email (stored hashed, see app/auth.py)."""
    __tablename__ = "login_codes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(254), index=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    used: Mapped[bool] = mapped_column(Boolean, default=False)


class AllowedEmail(Base):
    """An address allowed to sign in (Admin → Accès). An empty table means anyone may sign in."""
    __tablename__ = "allowed_emails"
    email: Mapped[str] = mapped_column(String(254), primary_key=True)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AppSetting(Base):
    """Small settings changed from the admin page (e.g. the invitation code)."""
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")


class Event(Base):
    """Light usage log for the other features: kind = quiz | orientation, label = module or option."""
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(32), index=True)
    label: Mapped[str] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)


log = logging.getLogger("db")


def _migrate() -> None:
    """Add columns introduced after the first release, without touching existing rows.
    SQLite's create_all never alters a table, so missing columns are added here (backup first)."""
    insp = inspect(engine)
    for table in Base.metadata.sorted_tables:
        if not insp.has_table(table.name):
            continue
        have = {c["name"] for c in insp.get_columns(table.name)}
        missing = [c for c in table.columns if c.name not in have]
        if not missing:
            continue
        if engine.url.get_backend_name() == "sqlite" and engine.url.database and os.path.exists(engine.url.database):
            backup = f"{engine.url.database}.{now():%Y%m%d-%H%M%S}.bak"
            shutil.copy2(engine.url.database, backup)
            log.warning("migration: backup of the database written to %s", backup)
        with engine.begin() as conn:
            for col in missing:
                conn.execute(text(f'ALTER TABLE {table.name} ADD COLUMN {col.name} {col.type.compile(engine.dialect)}'))
                if col.index:
                    conn.execute(text(f'CREATE INDEX IF NOT EXISTS ix_{table.name}_{col.name} ON {table.name} ({col.name})'))
            log.warning("migration: added %s to %s", [c.name for c in missing], table.name)


def init_db() -> None:
    Base.metadata.create_all(engine)
    _migrate()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
