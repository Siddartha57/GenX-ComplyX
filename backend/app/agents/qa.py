"""Employee Q&A assistant, grounded ONLY in approved policy sections.

Grounding is enforced in code: citations must be approved policy refs; an answer that
cites nothing valid is replaced with a "not covered - ask Compliance" response.
"""
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..llm import prompts
from ..llm.client import structured_call
from ..models import ActorType, Policy, User
from ..schemas import QACitation, QAOut
from ..services import audit
from .mapping import parse_policy_ref, policy_ref

AGENT = "Policy Q&A Agent"
NOT_COVERED = ("I couldn't find an approved policy that covers this. "
               "Please check with the Compliance team before going ahead.")


class QAResult(BaseModel):
    answer: str
    answer_type: Literal["yes", "no", "depends", "info", "not_covered"]
    citations: list[str] = Field(description='e.g. ["DP-POL-03 §4.1"]')
    confidence: float


def answer_question(db: Session, question: str, user: User | None) -> QAOut:
    approved = db.scalars(select(Policy).where(Policy.approved.is_(True)).order_by(Policy.id)).all()
    pols = [{"ref": policy_ref(p), "title": p.title, "section_title": p.section_title, "text": p.text}
            for p in approved]
    result = structured_call(
        "qa", system=prompts.QA_SYSTEM, prompt=prompts.qa_prompt(question, pols),
        schema=QAResult, mock_args={"question": question, "policies": pols}, max_tokens=4000,
    )

    by_key = {(p.code, p.section_ref): p for p in approved}
    cited, dropped = [], []
    for ref in result.citations:
        key = parse_policy_ref(ref)
        p = by_key.get(key) if key else None
        if p and p not in cited:
            cited.append(p)
        elif not p:
            dropped.append(ref)

    grounded = result.answer_type != "not_covered" and bool(cited)
    if grounded:
        out = QAOut(question=question, answer=result.answer.strip(), answer_type=result.answer_type,
                    grounded=True, confidence=round(min(max(result.confidence, 0.0), 1.0), 2),
                    citations=[QACitation(ref=policy_ref(p), title=p.title, section_title=p.section_title,
                                          text=p.text) for p in cited])
    else:
        out = QAOut(question=question, answer=NOT_COVERED, answer_type="not_covered",
                    grounded=False, confidence=0.0, citations=[])

    audit.log(db, actor_type=ActorType.ai, actor_name=AGENT, action="answered", entity_type="question",
              entity_code="Q&A",
              after={"question": question, "answer_type": out.answer_type,
                     "citations": [c.ref for c in out.citations], "asked_by": user.name if user else None},
              comment=("Ignored invalid or unapproved citations: " + ", ".join(dropped)) if dropped else "")
    db.commit()
    return out
