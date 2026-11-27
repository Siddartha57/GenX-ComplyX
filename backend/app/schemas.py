"""Pydantic API schemas (the API contract the React frontend is generated from)."""
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from .models import (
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
