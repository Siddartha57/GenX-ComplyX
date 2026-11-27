"""Pydantic API schemas (the API contract the React frontend is generated from)."""
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from .models import (
    ActionStatus,
    ActorType,
    Coverage,
    DocumentStatus,
    PipelineStep,
    ReviewStatus,
    Severity,
    SourceType,
    StepStatus,
    UserRole,
)


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------- reference data
class UserOut(ORMModel):
    id: int
    name: str
    role: UserRole
    department: str
    username: str | None
    is_active: bool


# ---------------------------------------------------------------- login & users
class LoginIn(BaseModel):
    username: str = Field(..., min_length=1, max_length=60)
    password: str = Field(..., min_length=1, max_length=128)
    role: UserRole = Field(..., description="Role selected on the login page; must match the account")


class TokenOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime
    user: UserOut


class DemoAccount(BaseModel):
    name: str
    role: UserRole
    department: str
    username: str
    password: str


_USERNAME = r"^[A-Za-z0-9._-]+$"


class UserCreateIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    username: str = Field(..., min_length=3, max_length=60, pattern=_USERNAME,
                          description="Letters, digits, dot, dash or underscore")
    password: str = Field(..., min_length=8, max_length=128)
    role: UserRole
    department: str = Field("", max_length=120)


class UserUpdateIn(BaseModel):
    role: UserRole | None = None
    department: str | None = Field(None, max_length=120)
    is_active: bool | None = None
    password: str | None = Field(None, min_length=8, max_length=128, description="Set a new password")


class PolicySectionOut(ORMModel):
    id: int
    section_ref: str
    section_title: str
    text: str
    linked_findings: int = 0


class PolicyOut(BaseModel):
    """A policy document = its sections grouped under one code."""
    code: str
    title: str
    owner: UserOut | None
    version: str
    approved: bool
    linked_findings: int
    sections: list[PolicySectionOut]


class ControlOut(ORMModel):
    id: int
    code: str
    name: str
    description: str
    owner: UserOut | None
    system: str
    frequency: str
    policy_code: str
    linked_findings: int = 0


class SeedResult(BaseModel):
    users: int
    policies: int
    policy_sections: int
    controls: int


# ---------------------------------------------------------------- documents
class FromUrlIn(BaseModel):
    url: HttpUrl
    regulator: str | None = Field(None, max_length=40, description="Leave empty to auto-detect")
    title: str | None = Field(None, max_length=300, description="Leave empty to auto-detect")


class ClauseOut(ORMModel):
    id: int
    clause_ref: str
    text: str
    seq: int


class PipelineStepOut(ORMModel):
    step: PipelineStep
    status: StepStatus
    message: str
    started_at: datetime | None
    finished_at: datetime | None


class FindingBrief(ORMModel):
    """Small summary of an obligation's finding, shown on obligation cards."""
    id: int
    code: str
    coverage: Coverage
    severity: Severity
    review_status: ReviewStatus


class ObligationOut(ORMModel):
    id: int
    code: str
    clause_id: int | None
    clause_ref: str
    quote: str
    requirement: str
    actor: str
    deadline_text: str
    due_date: date | None
    confidence: float
    citation_verified: bool
    plain_summary: str
    finding: FindingBrief | None = None


class DocumentOut(ORMModel):
    id: int
    code: str
    title: str
    regulator: str
    ref_no: str
    issue_date: date | None
    source_type: SourceType
    source: str
    is_sample: bool
    status: DocumentStatus
    page_count: int
    created_at: datetime
    clause_count: int = 0
    obligation_count: int = 0
    pending_review_count: int = 0


class DocumentDetail(DocumentOut):
    summary: list[str]
    clauses: list[ClauseOut]
    obligations: list[ObligationOut]
    pipeline: list[PipelineStepOut]


# ---------------------------------------------------------------- findings & review
class DocumentBrief(ORMModel):
    id: int
    code: str
    title: str
    regulator: str
    ref_no: str


class PolicySectionLink(BaseModel):
    id: int
    ref: str                 # "IS-POL-07 §5.2"
    code: str
    title: str
    section_title: str
    text: str
    owner: UserOut | None
    approved: bool


class ActionOut(BaseModel):
    id: int
    code: str
    finding_id: int
    finding_code: str
    title: str
    description: str
    owner: UserOut | None
    status: ActionStatus
    due_date: date | None
    is_overdue: bool
    severity: Severity
    regulator: str
    document_code: str
    clause_ref: str
    policy_code: str
    policy_current_text: str
    policy_proposed_text: str
    updated_at: datetime


class FindingListItem(BaseModel):
    id: int
    code: str
    obligation_code: str
    requirement: str
    document: DocumentBrief
    clause_ref: str
    coverage: Coverage
    severity: Severity
    confidence: float
    citation_verified: bool
    review_status: ReviewStatus
    due_date: date | None
    action_count: int
    created_at: datetime


class ClauseRef(BaseModel):
    id: int | None
    clause_ref: str
    text: str


class ObligationDetail(ORMModel):
    id: int
    code: str
    clause_ref: str
    quote: str
    requirement: str
    actor: str
    deadline_text: str
    due_date: date | None
    confidence: float
    citation_verified: bool
    plain_summary: str


class FindingDetail(FindingListItem):
    obligation: ObligationDetail
    clause: ClauseRef
    rationale: str
    policies: list[PolicySectionLink]
    controls: list[ControlOut]
    actions: list[ActionOut]
    reviewer: UserOut | None
    reviewer_comment: str
    reviewed_at: datetime | None
    original_ai_output: dict[str, Any]


class ActionEdit(BaseModel):
    id: int
    owner_id: int | None = None
    title: str | None = Field(None, min_length=3, max_length=300)
    description: str | None = None
    due_date: date | None = None
    policy_proposed_text: str | None = None


class FindingEdits(BaseModel):
    coverage: Coverage | None = None
    severity: Severity | None = None
    rationale: str | None = Field(None, min_length=3)
    actions: list[ActionEdit] = []


class ReviewIn(BaseModel):
    decision: Literal["approve", "edit", "reject"]
    comment: str = Field("", max_length=2000)
    edits: FindingEdits | None = None


# ---------------------------------------------------------------- actions
class ActionUpdateIn(BaseModel):
    status: Literal["open", "in_progress", "done"]
    comment: str = Field("", max_length=2000)


# ---------------------------------------------------------------- dashboard
class DeadlineItem(BaseModel):
    finding_id: int
    finding_code: str
    obligation_code: str
    requirement: str
    regulator: str
    document_code: str
    severity: Severity
    owner: str | None
    due_date: date
    days_left: int
    status: str              # "pending_review" or the earliest open action status


class DashboardOut(BaseModel):
    today: date
    open_obligations: int
    pending_review: int
    critical_gaps: int
    overdue_actions: int
    due_next_30_days: int
    by_severity: dict[str, int]
    by_coverage: dict[str, int]
    by_regulator: dict[str, int]
    actions_by_status: dict[str, int]
    upcoming_deadlines: list[DeadlineItem]
    recent_documents: list[DocumentOut]


# ---------------------------------------------------------------- audit
class AuditOut(ORMModel):
    id: int
    ts: datetime
    actor_type: ActorType
    actor_name: str
    action: str
    entity_type: str
    entity_code: str
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    comment: str


# ---------------------------------------------------------------- traceability
class TraceItem(BaseModel):
    finding_id: int
    finding_code: str
    coverage: Coverage
    severity: Severity
    review_status: ReviewStatus
    obligation_code: str
    requirement: str
    document: DocumentBrief
    clause_ref: str
    quote: str


class TraceSection(BaseModel):
    section_ref: str
    section_title: str
    findings: list[TraceItem]


class TraceabilityOut(BaseModel):
    code: str
    title: str
    sections: list[TraceSection]


# ---------------------------------------------------------------- Q&A
class QAIn(BaseModel):
    question: str = Field(..., min_length=5, max_length=1000)


class QACitation(BaseModel):
    ref: str
    title: str
    section_title: str
    text: str


class QAOut(BaseModel):
    question: str
    answer: str
    answer_type: Literal["yes", "no", "depends", "info", "not_covered"]
    grounded: bool
    confidence: float
    citations: list[QACitation]


class EscalateIn(BaseModel):
    question: str = Field(..., min_length=5, max_length=1000)
    note: str = Field("", max_length=2000)
