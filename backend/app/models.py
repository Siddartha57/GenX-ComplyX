"""SQLAlchemy ORM models — the complete, frozen schema for ComplyX.

Every status/enum column is stored as a string but validated against a Python
StrEnum, so invalid values can never reach the database.
"""
from datetime import date, datetime, timezone
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    DDL,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    event,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _enum(e: type[StrEnum]) -> Enum:
    # Stored as VARCHAR (portable to Postgres), validated on write.
    return Enum(e, native_enum=False, validate_strings=True, length=20,
                values_callable=lambda x: [m.value for m in x])


# ---------------------------------------------------------------- enums
class UserRole(StrEnum):
    officer = "officer"    # compliance officer — reviews findings
    owner = "owner"        # control / policy owner — receives action items
    employee = "employee"  # uses the policy Q&A


class SourceType(StrEnum):
    pdf = "pdf"
    url = "url"


class DocumentStatus(StrEnum):
    ingested = "ingested"    # text + clauses stored
    analysing = "analysing"  # pipeline running
    analysed = "analysed"    # findings produced
    error = "error"


class PipelineStep(StrEnum):
    ingestion = "ingestion"
    extraction = "extraction"
    citation_check = "citation_check"
    mapping = "mapping"
    drafting = "drafting"


class StepStatus(StrEnum):
    pending = "pending"
    running = "running"
    done = "done"
    error = "error"


class Coverage(StrEnum):
    covered = "covered"
    partial = "partial"
    gap = "gap"


class Severity(StrEnum):
    critical = "critical"
    high = "high"
    medium = "medium"
    low = "low"


class ReviewStatus(StrEnum):
    pending_review = "pending_review"
    approved = "approved"
    edited = "edited"      # approved with officer edits
    rejected = "rejected"


class LinkTarget(StrEnum):
    policy = "policy"
    control = "control"


class ActionStatus(StrEnum):
    draft = "draft"            # AI-drafted, waiting for finding approval
    open = "open"
    in_progress = "in_progress"
    done = "done"
    cancelled = "cancelled"    # finding rejected


class ActorType(StrEnum):
    ai = "ai"
    human = "human"


# ---------------------------------------------------------------- tables
class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    role: Mapped[UserRole] = mapped_column(_enum(UserRole))
    department: Mapped[str] = mapped_column(String(120), default="")
    # login (nullable only so older databases can be upgraded in place - see db.init_db)
    username: Mapped[str | None] = mapped_column(String(60), unique=True, nullable=True)
    password_hash: Mapped[str] = mapped_column(String(200), default="")
    is_active: Mapped[bool] = mapped_column(default=True)


class Document(Base):
    """A regulatory circular / regulation."""
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)          # DOC-001
    title: Mapped[str] = mapped_column(String(300))
    regulator: Mapped[str] = mapped_column(String(40))                  # RBI / SEBI / IRDAI / MeitY
    ref_no: Mapped[str] = mapped_column(String(120), default="")
    issue_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_type: Mapped[SourceType] = mapped_column(_enum(SourceType))
    source: Mapped[str] = mapped_column(String(1000))                   # original filename or URL
    content_hash: Mapped[str] = mapped_column(String(64), index=True, default="")  # sha256 → duplicate detection
    page_count: Mapped[int] = mapped_column(Integer, default=0)
    summary: Mapped[list[str]] = mapped_column(JSON, default=list)      # plain-language bullets
    is_sample: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[DocumentStatus] = mapped_column(_enum(DocumentStatus), default=DocumentStatus.ingested)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    clauses: Mapped[list["Clause"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="Clause.seq")
    obligations: Mapped[list["Obligation"]] = relationship(
        back_populates="document", cascade="all, delete-orphan")
    pipeline_runs: Mapped[list["PipelineRun"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="PipelineRun.id")


class Clause(Base):
    __tablename__ = "clauses"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    clause_ref: Mapped[str] = mapped_column(String(40))   # "4.2", "8(6)", "3(a)"
    text: Mapped[str] = mapped_column(Text)
    seq: Mapped[int] = mapped_column(Integer)             # order within the document

    document: Mapped[Document] = relationship(back_populates="clauses")


class PipelineRun(Base):
    """One row per agent step per analysis run — drives the progress strip in the UI."""
    __tablename__ = "pipeline_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    step: Mapped[PipelineStep] = mapped_column(_enum(PipelineStep))
    status: Mapped[StepStatus] = mapped_column(_enum(StepStatus), default=StepStatus.pending)
    message: Mapped[str] = mapped_column(String(500), default="")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    document: Mapped[Document] = relationship(back_populates="pipeline_runs")


class Policy(Base):
    """One section of the internal policy handbook (the unit we map/cite)."""
    __tablename__ = "policies"
    __table_args__ = (UniqueConstraint("code", "section_ref", name="uq_policy_section"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), index=True)        # IS-POL-07
    title: Mapped[str] = mapped_column(String(200))                  # Incident Response Policy
    section_ref: Mapped[str] = mapped_column(String(20))             # 5.2
    section_title: Mapped[str] = mapped_column(String(200))
    text: Mapped[str] = mapped_column(Text)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    version: Mapped[str] = mapped_column(String(20), default="1.0")
    approved: Mapped[bool] = mapped_column(Boolean, default=True)    # Q&A uses approved only

    owner: Mapped[User | None] = relationship()


class Control(Base):
    """One row of the control register."""
    __tablename__ = "controls"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)       # CTRL-IT-014
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    system: Mapped[str] = mapped_column(String(120), default="")
    frequency: Mapped[str] = mapped_column(String(60), default="")
    policy_code: Mapped[str] = mapped_column(String(20), default="")  # linked policy, e.g. IS-POL-07

    owner: Mapped[User | None] = relationship()


class Obligation(Base):
    __tablename__ = "obligations"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)       # OBL-007
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    clause_id: Mapped[int | None] = mapped_column(ForeignKey("clauses.id", ondelete="SET NULL"), nullable=True)
    clause_ref: Mapped[str] = mapped_column(String(40))              # as cited by the AI
    quote: Mapped[str] = mapped_column(Text)                         # verbatim text from the clause
    requirement: Mapped[str] = mapped_column(Text)                   # what must be done
    actor: Mapped[str] = mapped_column(String(200))                  # by whom
    deadline_text: Mapped[str] = mapped_column(String(300), default="")  # by when (as written)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    confidence: Mapped[float] = mapped_column(Float)
    citation_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    plain_summary: Mapped[str] = mapped_column(Text, default="")

    document: Mapped[Document] = relationship(back_populates="obligations")
    clause: Mapped[Clause | None] = relationship()
    finding: Mapped["Finding | None"] = relationship(
        back_populates="obligation", cascade="all, delete-orphan", uselist=False)


class Finding(Base):
    """Mapping + gap analysis for one obligation. Always reviewed by an officer."""
    __tablename__ = "findings"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)       # F-012
    obligation_id: Mapped[int] = mapped_column(
        ForeignKey("obligations.id", ondelete="CASCADE"), unique=True)
    coverage: Mapped[Coverage] = mapped_column(_enum(Coverage))
    severity: Mapped[Severity] = mapped_column(_enum(Severity))
    rationale: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column(Float)
    review_status: Mapped[ReviewStatus] = mapped_column(
        _enum(ReviewStatus), default=ReviewStatus.pending_review, index=True)
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewer_comment: Mapped[str] = mapped_column(Text, default="")
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    original_ai_output: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # untouched AI version
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    obligation: Mapped[Obligation] = relationship(back_populates="finding")
    reviewer: Mapped[User | None] = relationship()
    links: Mapped[list["FindingLink"]] = relationship(
        back_populates="finding", cascade="all, delete-orphan")
    actions: Mapped[list["ActionItem"]] = relationship(
        back_populates="finding", cascade="all, delete-orphan")


class FindingLink(Base):
    """Finding ↔ policy section / control (many-to-many, enables reverse traceability)."""
    __tablename__ = "finding_links"

    finding_id: Mapped[int] = mapped_column(
        ForeignKey("findings.id", ondelete="CASCADE"), primary_key=True)
    target_type: Mapped[LinkTarget] = mapped_column(_enum(LinkTarget), primary_key=True)
    target_id: Mapped[int] = mapped_column(Integer, primary_key=True)  # policies.id or controls.id

    finding: Mapped[Finding] = relationship(back_populates="links")


class ActionItem(Base):
    __tablename__ = "action_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)       # ACT-004
    finding_id: Mapped[int] = mapped_column(ForeignKey("findings.id", ondelete="CASCADE"), index=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    policy_code: Mapped[str] = mapped_column(String(40), default="")       # policy the update targets
    policy_current_text: Mapped[str] = mapped_column(Text, default="")     # redline: before
    policy_proposed_text: Mapped[str] = mapped_column(Text, default="")    # redline: after
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[ActionStatus] = mapped_column(_enum(ActionStatus), default=ActionStatus.draft, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    finding: Mapped[Finding] = relationship(back_populates="actions")
    owner: Mapped[User | None] = relationship()


class AuditLog(Base):
    """Append-only trail of every AI output and human decision.
    UPDATE/DELETE are blocked at the database level by triggers (see below)."""
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    actor_type: Mapped[ActorType] = mapped_column(_enum(ActorType))
    actor_name: Mapped[str] = mapped_column(String(120))        # "Extraction Agent" / "Priya Menon"
    action: Mapped[str] = mapped_column(String(40))             # ingested / extracted / approved / ...
    entity_type: Mapped[str] = mapped_column(String(40))        # document / obligation / finding / action
    entity_code: Mapped[str] = mapped_column(String(40), index=True)
    before: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    after: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    comment: Mapped[str] = mapped_column(Text, default="")


# Database-level immutability for the audit trail (SQLite + Postgres-compatible intent).
for _op in ("UPDATE", "DELETE"):
    event.listen(
        AuditLog.__table__,
        "after_create",
        DDL(
            f"CREATE TRIGGER IF NOT EXISTS audit_log_no_{_op.lower()} "
            f"BEFORE {_op} ON audit_log "
            "BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;"
        ).execute_if(dialect="sqlite"),
    )
