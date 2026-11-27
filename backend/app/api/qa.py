"""Employee policy Q&A (bonus feature)."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..agents.qa import answer_question
from ..db import get_db
from ..llm.client import LLMError
from ..models import ActorType, User
from ..schemas import EscalateIn, QAIn, QAOut
from ..services import audit
from .deps import current_user

router = APIRouter(prefix="/qa", tags=["policy Q&A"])


@router.post("", response_model=QAOut)
def ask(body: QAIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Answer from APPROVED policies only, with citations; 'not_covered' when nothing applies."""
    try:
        return answer_question(db, body.question.strip(), user)
    except LLMError as e:
        raise HTTPException(status_code=503, detail=str(e))


@router.post("/escalate", status_code=201)
def escalate(body: EscalateIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """'Raise to Compliance' - records the unanswered question for the compliance team."""
    entry = audit.log(db, actor_type=ActorType.human, actor_name=user.name,
                      action="escalated", entity_type="question", entity_code="Q&A",
                      after={"question": body.question.strip()}, comment=body.note.strip())
    db.commit()
    return {"id": entry.id, "message": "Your question has been sent to the Compliance team."}
