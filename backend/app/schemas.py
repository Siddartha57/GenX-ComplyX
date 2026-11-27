"""Pydantic API schemas (the API contract the React frontend is generated from)."""
from pydantic import BaseModel, ConfigDict

from .models import UserRole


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
