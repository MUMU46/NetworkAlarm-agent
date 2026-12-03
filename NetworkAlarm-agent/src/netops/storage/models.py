"""Business rows only. LangGraph exclusively owns its checkpoint tables."""

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import UserDefinedType


class Base(DeclarativeBase):
    pass


def uid():
    return str(uuid.uuid4())


class Identity:
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=uid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Incident(Identity, Base):
    __tablename__ = "incidents"
    title: Mapped[str] = mapped_column(Text)
    report_text: Mapped[str] = mapped_column(Text)
    target_hint: Mapped[dict] = mapped_column(JSONB, default=dict)
    client_request_id: Mapped[str] = mapped_column(String(100), unique=True)
    status: Mapped[str] = mapped_column(String, default="DIAGNOSING")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    __table_args__ = (
        CheckConstraint("status IN ('OPEN','DIAGNOSING','AWAITING_REPAIR','RESOLVED','CLOSED')"),
    )


class Session(Identity, Base):
    __tablename__ = "sessions"
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id"), unique=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Run(Identity, Base):
    __tablename__ = "runs"
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id"))
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id"))
    initial_message_id: Mapped[str] = mapped_column(
        ForeignKey(
            "messages.id", use_alter=True, name="run_initial_message", deferrable=True, initially="DEFERRED"
        )
    )
    mode: Mapped[str] = mapped_column(String, default="diagnose")
    status: Mapped[str] = mapped_column(String, default="QUEUED")
    agent_version: Mapped[str] = mapped_column(String)
    knowledge_version: Mapped[str] = mapped_column(String)
    model_mode: Mapped[str] = mapped_column(String)
    error_code: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    __table_args__ = (
        CheckConstraint(
            "status IN ('QUEUED','RUNNING','WAITING_HUMAN','SUCCEEDED','FAILED','CANCELLED','RECOVERY_REQUIRED')"
        ),
        CheckConstraint("mode IN ('diagnose','verify')"),
        Index(
            "one_active_run",
            "incident_id",
            unique=True,
            postgresql_where=text("status IN ('QUEUED','RUNNING','WAITING_HUMAN','RECOVERY_REQUIRED')"),
        ),
    )


class Message(Identity, Base):
    __tablename__ = "messages"
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id"))
    run_id: Mapped[str | None] = mapped_column(ForeignKey("runs.id"))
    role: Mapped[str] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String)
    content: Mapped[str] = mapped_column(Text)
    request_id: Mapped[str | None] = mapped_column(String)
    client_message_id: Mapped[str | None] = mapped_column(String(100))
    dedup_key: Mapped[str | None] = mapped_column(String, unique=True)
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    __table_args__ = (UniqueConstraint("session_id", "client_message_id"),)


class Job(Identity, Base):
    __tablename__ = "jobs"
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"))
    kind: Mapped[str] = mapped_column(String)
    input_message_id: Mapped[str] = mapped_column(ForeignKey("messages.id"))
    request_id: Mapped[str | None] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default="READY")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    __table_args__ = (
        UniqueConstraint("run_id", "kind", "input_message_id"),
        CheckConstraint("status IN ('READY','RUNNING','DONE','FAILED','CANCELLED')"),
        CheckConstraint(
            "(kind='START' AND request_id IS NULL) OR (kind='RESUME' AND request_id IS NOT NULL)"
        ),
        Index(
            "one_active_job", "run_id", unique=True, postgresql_where=text("status IN ('READY','RUNNING')")
        ),
        Index(
            "one_resume_per_request",
            "run_id",
            "request_id",
            unique=True,
            postgresql_where=text("kind='RESUME'"),
        ),
        Index("ready_jobs", "available_at", postgresql_where=text("status='READY'")),
    )


class ToolCall(Identity, Base):
    __tablename__ = "tool_calls"
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"))
    action_id: Mapped[str] = mapped_column(String)
    tool_name: Mapped[str] = mapped_column(String)
    arguments: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String)
    result: Mapped[dict] = mapped_column(JSONB)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)
    __table_args__ = (UniqueConstraint("run_id", "action_id"),)


class Evidence(Identity, Base):
    __tablename__ = "evidence"
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"))
    source_type: Mapped[str] = mapped_column(String)
    source_ref: Mapped[str] = mapped_column(String)
    source_item_key: Mapped[str] = mapped_column(String)
    entity_id: Mapped[str] = mapped_column(String)
    observation_type: Mapped[str] = mapped_column(String)
    value: Mapped[dict] = mapped_column(JSONB)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    verification_status: Mapped[str] = mapped_column(String, default="OBSERVED")
    __table_args__ = (UniqueConstraint("run_id", "source_type", "source_ref", "source_item_key"),)


class DiagnosisReport(Identity, Base):
    __tablename__ = "diagnosis_reports"
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), unique=True)
    outcome: Mapped[str] = mapped_column(String)
    content: Mapped[dict] = mapped_column(JSONB)


class RunEvent(Base):
    __tablename__ = "run_events"
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), primary_key=True)
    seq: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String)
    payload: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SimulatorInstance(Base):
    __tablename__ = "simulator_instances"
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id"), primary_key=True)
    state: Mapped[dict] = mapped_column(JSONB)


class DenseVector(UserDefinedType):
    cache_ok = True

    def get_col_spec(self, **kw):
        return "vector(1024)"


class KnowledgeBase(DeclarativeBase):
    """Separate metadata keeps frozen 001 create_all from acquiring future tables.

    Same PostgreSQL engine and sessions; this is not a second database/store.
    """


class KnowledgeIndexVersion(KnowledgeBase):
    __tablename__ = "knowledge_index_versions"
    index_version: Mapped[str] = mapped_column(String, primary_key=True)
    source_knowledge_version: Mapped[str] = mapped_column(String)
    source_manifest_hash: Mapped[str] = mapped_column(String)
    config: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String)
    counts: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (CheckConstraint("status IN ('BUILDING','READY','FAILED')"),)


class KnowledgeUnit(KnowledgeBase):
    __tablename__ = "knowledge_units"
    index_version: Mapped[str] = mapped_column(
        ForeignKey("knowledge_index_versions.index_version"), primary_key=True
    )
    unit_id: Mapped[str] = mapped_column(String, primary_key=True)
    parent_id: Mapped[str] = mapped_column(String)
    library: Mapped[str] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String)
    record_kind: Mapped[str] = mapped_column(String)
    codes: Mapped[list] = mapped_column(JSONB)
    source_path: Mapped[str] = mapped_column(Text)
    section: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String)
    body_text: Mapped[str | None] = mapped_column(Text)
    ranking_text: Mapped[str | None] = mapped_column(Text)
    sop_refs: Mapped[list] = mapped_column(JSONB)
    coverage: Mapped[str] = mapped_column(Text)
    embedding: Mapped[str | None] = mapped_column(DenseVector())
    __table_args__ = (
        CheckConstraint("record_kind IN ('parent','child','both')"),
        CheckConstraint(
            "(record_kind='child' AND body_text IS NULL AND ranking_text IS NOT NULL) OR (record_kind='parent' AND body_text IS NOT NULL AND ranking_text IS NULL AND embedding IS NULL) OR (record_kind='both' AND body_text IS NOT NULL AND ranking_text IS NOT NULL)"
        ),
        Index("knowledge_scope", "index_version", "library", "record_kind"),
    )
