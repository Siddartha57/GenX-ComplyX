"""Mapping & gap agent: obligation -> approved policy sections + controls -> coverage + severity.

The AI proposes; code then validates every reference, enforces the severity rubric and
guarantees exactly one finding per obligation, each starting in `pending_review`.
"""
import re
from datetime import date

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..llm import prompts
from ..llm.client import structured_call
from ..models import (
    ActorType,
    Control,
    Coverage,
    Document,
    Finding,
    FindingLink,
    LinkTarget,
    Obligation,
    Policy,
    ReviewStatus,
    Severity,
)
from ..services import audit, severity as rubric
from ..services.codes import next_code

AGENT = "Mapping Agent"
_POLICY_REF = re.compile(r"([A-Z]+-POL-\d+)\s*§?\s*([\w.]+)")


class MappedFinding(BaseModel):
    obligation_code: str
    policy_refs: list[str] = Field(description='e.g. ["IS-POL-07 §5.2"]')
    control_codes: list[str] = Field(description='e.g. ["CTRL-IT-014"]')
    coverage: Coverage
    severity: Severity
    rationale: str
    confidence: float = Field(description="0.0 - 1.0")


class MappingResult(BaseModel):
    findings: list[MappedFinding]


def policy_ref(p: Policy) -> str:
    return f"{p.code} §{p.section_ref}"


def parse_policy_ref(ref: str) -> tuple[str, str] | None:
    m = _POLICY_REF.search(ref)
    return (m.group(1), m.group(2).rstrip(".")) if m else None


def _context(db: Session) -> tuple[list[Policy], list[Control]]:
    policies = db.scalars(select(Policy).where(Policy.approved.is_(True)).order_by(Policy.id)).all()
    controls = db.scalars(select(Control).options(selectinload(Control.owner)).order_by(Control.code)).all()
    return list(policies), list(controls)


def map_obligations(db: Session, doc: Document, today: date | None = None) -> MappingResult:
    """LLM call: propose a finding for every obligation of the document."""
    today = today or date.today()
    policies, controls = _context(db)
    obligations = db.scalars(select(Obligation).where(Obligation.document_id == doc.id)
                             .order_by(Obligation.id)).all()
    obs = [{"code": o.code, "clause_ref": o.clause_ref, "requirement": o.requirement, "actor": o.actor,
            "deadline_text": o.deadline_text, "due_date": o.due_date.isoformat() if o.due_date else "",
            "quote": o.quote} for o in obligations]
    pols = [{"ref": policy_ref(p), "code": p.code, "title": p.title, "section_title": p.section_title,
             "text": p.text} for p in policies]
    ctrls = [{"code": c.code, "name": c.name, "description": c.description, "system": c.system,
              "frequency": c.frequency, "policy_code": c.policy_code,
              "owner": c.owner.name if c.owner else ""} for c in controls]
    meta = {"title": doc.title, "regulator": doc.regulator, "ref_no": doc.ref_no}
    return structured_call(
        "mapping",
        system=prompts.MAPPING_SYSTEM,
        prompt=prompts.mapping_prompt(meta, obs, pols, ctrls, today.isoformat()),
        schema=MappingResult,
        mock_args={"obligations": obs, "policies": pols, "controls": ctrls},
    )


def store_findings(db: Session, doc: Document, result: MappingResult, today: date | None = None) -> dict:
    """Validate the AI's mapping, apply the severity rubric, persist findings + links + audit."""
    today = today or date.today()
    policies, controls = _context(db)
    policy_by_key = {(p.code, p.section_ref): p for p in policies}
    control_by_code = {c.code: c for c in controls}
    obligations = db.scalars(select(Obligation).where(Obligation.document_id == doc.id)
                             .options(selectinload(Obligation.finding)).order_by(Obligation.id)).all()
    proposals = {}
    for f in result.findings:
        proposals.setdefault(f.obligation_code.strip(), f)  # first proposal wins if duplicated

    counts = {c.value: 0 for c in Coverage}
    for ob in obligations:
        if ob.finding:                      # re-run: replace the previous finding
            db.delete(ob.finding)
            db.flush()
        notes = []
        p = proposals.get(ob.code)
        if p is None:
            p = MappedFinding(obligation_code=ob.code, policy_refs=[], control_codes=[],
                              coverage=Coverage.gap, severity=Severity.high, confidence=0.3,
                              rationale="The AI returned no mapping for this obligation; "
                                        "treated as a gap until the compliance officer reviews it.")
            notes.append("No AI mapping returned - defaulted to gap")

        linked_policies, linked_controls = [], []
        for ref in p.policy_refs:
            key = parse_policy_ref(ref)
            if key and key in policy_by_key and policy_by_key[key] not in linked_policies:
                linked_policies.append(policy_by_key[key])
            else:
                notes.append(f"Ignored unknown or unapproved policy reference '{ref}'")
        for code in p.control_codes:
            c = control_by_code.get(code.strip())
            if c and c not in linked_controls:
                linked_controls.append(c)
            elif not c:
                notes.append(f"Ignored unknown control '{code}'")

        coverage = p.coverage
        if coverage != Coverage.gap and not linked_policies and not linked_controls:
            coverage = Coverage.gap
            notes.append(f"Coverage changed from {p.coverage.value} to gap: no valid policy or control cited")

        sev, sev_note = rubric.apply_rubric(coverage, p.severity, ob.due_date,
                                            f"{ob.requirement} {ob.quote}", today)
        if sev_note:
            notes.append(sev_note)

        finding = Finding(
            code=next_code(db, Finding, "F"),
            obligation=ob,  # via relationship so ob.finding is in sync immediately
            coverage=coverage,
            severity=sev,
            rationale=p.rationale.strip(),
            confidence=round(min(max(p.confidence, 0.0), 1.0, ob.confidence), 2),
            review_status=ReviewStatus.pending_review,
            original_ai_output=p.model_dump(mode="json"),
        )
        finding.links = ([FindingLink(target_type=LinkTarget.policy, target_id=x.id) for x in linked_policies]
                         + [FindingLink(target_type=LinkTarget.control, target_id=x.id) for x in linked_controls])
        db.add(finding)
        db.flush()
        counts[coverage.value] += 1

        audit.log(db, actor_type=ActorType.ai, actor_name=AGENT, action="mapped",
                  entity_type="finding", entity_code=finding.code,
                  after={"obligation": ob.code, "coverage": coverage, "severity": sev,
                         "policies": [policy_ref(x) for x in linked_policies],
                         "controls": [x.code for x in linked_controls],
                         "rationale": finding.rationale, "confidence": finding.confidence,
                         "review_status": finding.review_status},
                  comment="; ".join(notes))
    db.flush()
    return counts
