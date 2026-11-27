"""Obligation extraction agent: clauses -> obligations (what / who / by when) + plain summary.

Two steps, so the orchestrator can report them separately in the UI progress strip:
    result = extract(doc)                         # LLM call       (step: extraction)
    stats  = store_obligations(db, doc, result)   # citation check (step: citation_check)
"""
from datetime import date

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..llm import prompts
from ..llm.client import structured_call
from ..models import ActorType, Document, Obligation
from ..services import audit, citations
from ..services.codes import next_code

AGENT = "Extraction Agent"


# ---------------------------------------------------------------- LLM output schema
class ExtractedObligation(BaseModel):
    clause_ref: str = Field(description="Exactly one of the provided clause refs")
    quote: str = Field(description="Verbatim span copied from that clause")
    requirement: str
    actor: str
    deadline_text: str = Field(description='Timing as written, or ""')
    due_date: str = Field(description='YYYY-MM-DD compliance date, or ""')
    confidence: float = Field(description="0.0 - 1.0")
    plain_summary: str


class ExtractionResult(BaseModel):
    summary: list[str] = Field(description="3-5 plain-language bullets")
    obligations: list[ExtractedObligation]


# ---------------------------------------------------------------- agent
def extract(doc: Document, today: date | None = None) -> ExtractionResult:
    today = today or date.today()
    meta = {"title": doc.title, "regulator": doc.regulator, "ref_no": doc.ref_no,
            "issue_date": doc.issue_date.isoformat() if doc.issue_date else ""}
    clauses = [(c.clause_ref, c.text) for c in doc.clauses]
    return structured_call(
        "extraction",
        system=prompts.EXTRACTION_SYSTEM,
        prompt=prompts.extraction_prompt(meta, clauses, today.isoformat()),
        schema=ExtractionResult,
        mock_args={"meta": meta, "clauses": clauses},
    )


def _parse_iso(value: str) -> date | None:
    try:
        return date.fromisoformat(value.strip()) if value and value.strip() else None
    except ValueError:
        return None


def store_obligations(db: Session, doc: Document, result: ExtractionResult) -> dict:
    """Verify every citation, then persist obligations + summary with audit entries.
    Replaces any previous obligations of this document (re-analysis)."""
    # Query the DB (not the possibly-stale doc.obligations collection) so re-runs never duplicate.
    for old in db.scalars(select(Obligation).where(Obligation.document_id == doc.id)):
        db.delete(old)
    db.flush()

    clauses = list(doc.clauses)
    seen: set[tuple[int | None, str]] = set()
    stored, verified, corrected = [], 0, 0
    for item in result.obligations:
        check = citations.verify(item.clause_ref, item.quote, clauses)
        key = (check.clause.id if check.clause else None, citations.normalise(item.quote))
        if key in seen:
            continue  # the model listed the same obligation twice
        seen.add(key)

        ob = Obligation(
            code=next_code(db, Obligation, "OBL"),
            document_id=doc.id,
            clause_id=check.clause.id if check.clause else None,
            clause_ref=check.clause.clause_ref if check.clause else item.clause_ref,
            quote=item.quote.strip(),
            requirement=item.requirement.strip(),
            actor=item.actor.strip()[:200],
            deadline_text=item.deadline_text.strip()[:300],
            due_date=_parse_iso(item.due_date),
            confidence=round(citations.capped_confidence(item.confidence, check.verified), 2),
            citation_verified=check.verified,
            plain_summary=item.plain_summary.strip(),
        )
        db.add(ob)
        db.flush()
        stored.append(ob)
        verified += check.verified
        corrected += bool(check.corrected_from)

        audit.log(db, actor_type=ActorType.ai, actor_name=AGENT, action="extracted",
                  entity_type="obligation", entity_code=ob.code,
                  after={"document": doc.code, "clause_ref": ob.clause_ref, "quote": ob.quote,
                         "requirement": ob.requirement, "actor": ob.actor,
                         "deadline_text": ob.deadline_text, "due_date": ob.due_date,
                         "confidence": ob.confidence, "citation_verified": ob.citation_verified,
                         "ai_reported_confidence": item.confidence, "ai_clause_ref": item.clause_ref},
                  comment=check.note)

    doc.summary = [s.strip() for s in result.summary if s.strip()][:6]
    audit.log(db, actor_type=ActorType.ai, actor_name=AGENT, action="summarised",
              entity_type="document", entity_code=doc.code,
              after={"summary": doc.summary, "obligations": len(stored)})
    stats = {"obligations": len(stored), "verified": verified, "corrected": corrected,
             "unverified": len(stored) - verified}
    audit.log(db, actor_type=ActorType.ai, actor_name="Citation Verifier", action="citations_checked",
              entity_type="document", entity_code=doc.code, after=stats)
    db.flush()
    db.expire(doc, ["obligations"])  # reload the collection on next access
    return stats
