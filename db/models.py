import uuid
from sqlalchemy import (
    Column,
    BigInteger,
    Text,
    String,
    DateTime,
    ForeignKey,
    Integer,
    UniqueConstraint,
    Index,
    JSON,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import declarative_base, relationship
try:
    from pgvector.sqlalchemy import Vector
except ImportError:
    Vector = None

Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    github_id = Column(BigInteger, unique=True, nullable=True, index=True)
    github_login = Column(Text, nullable=False, index=True)
    avatar_url = Column(Text, nullable=True)
    encrypted_token = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    runs = relationship("Run", back_populates="user", cascade="all, delete-orphan")
    sessions = relationship("Session", back_populates="user", cascade="all, delete-orphan")

    def to_dict(self):
        return {
            "id": self.id,
            "github_id": self.github_id,
            "github_login": self.github_login,
            "avatar_url": self.avatar_url,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Session(Base):
    __tablename__ = "sessions"

    id = Column(String(128), primary_key=True)
    user_id = Column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    user = relationship("User", back_populates="sessions")

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
        }


class Run(Base):
    __tablename__ = "runs"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    repo = Column(Text, nullable=False)
    task = Column(Text, nullable=False)
    parent_run_id = Column(PG_UUID(as_uuid=True), ForeignKey("runs.id", ondelete="SET NULL"), nullable=True)
    status = Column(Text, nullable=False, default="queued", index=True)
    branch = Column(Text, nullable=True)
    pr_url = Column(Text, nullable=True)
    steps = Column(Integer, default=0, nullable=False)
    tokens_in = Column(Integer, default=0, nullable=False)
    tokens_out = Column(Integer, default=0, nullable=False)
    error = Column(Text, nullable=True)
    trace_url = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User", back_populates="runs")
    events = relationship(
        "RunEvent",
        back_populates="run",
        cascade="all, delete-orphan",
        order_by="RunEvent.seq",
    )

    __table_args__ = (
        Index("ix_runs_user_created", "user_id", "created_at"),
    )

    def to_dict(self):
        return {
            "id": str(self.id),
            "user_id": self.user_id,
            "repo": self.repo,
            "task": self.task,
            "parent_run_id": str(self.parent_run_id) if self.parent_run_id else None,
            "status": self.status,
            "branch": self.branch,
            "pr_url": self.pr_url,
            "steps": self.steps,
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
            "error": self.error,
            "trace_url": self.trace_url,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
        }


class RunEvent(Base):
    __tablename__ = "run_events"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    run_id = Column(PG_UUID(as_uuid=True), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False, index=True)
    seq = Column(Integer, nullable=False)
    type = Column(Text, nullable=False)
    payload = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    run = relationship("Run", back_populates="events")

    __table_args__ = (
        UniqueConstraint("run_id", "seq", name="uq_run_events_run_id_seq"),
        Index("ix_run_events_run_seq", "run_id", "seq"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "run_id": str(self.run_id),
            "seq": self.seq,
            "type": self.type,
            "payload": self.payload,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Chunk(Base):
    __tablename__ = "chunks"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    repo = Column(Text, nullable=False, index=True)
    commit_sha = Column(Text, nullable=False)
    path = Column(Text, nullable=False, index=True)
    start_line = Column(Integer, nullable=False)
    end_line = Column(Integer, nullable=False)
    kind = Column(Text, nullable=False)
    symbol = Column(Text, nullable=True)
    content = Column(Text, nullable=False)
    content_hash = Column(Text, nullable=False)
    embedding = Column(Vector(768) if Vector is not None else Text, nullable=True)

    __table_args__ = (
        Index("ix_chunks_repo_path", "repo", "path"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "repo": self.repo,
            "commit_sha": self.commit_sha,
            "path": self.path,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "kind": self.kind,
            "symbol": self.symbol,
            "content": self.content,
            "content_hash": self.content_hash,
            "span": f"{self.path}:{self.start_line}-{self.end_line}",
        }


class RepoIndexState(Base):
    __tablename__ = "repo_index_state"

    repo = Column(Text, primary_key=True)
    last_sha = Column(Text, nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    def to_dict(self):
        return {
            "repo": self.repo,
            "last_sha": self.last_sha,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
