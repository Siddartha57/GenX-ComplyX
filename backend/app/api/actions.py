"""Action items for control / policy owners."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..db import get_db
from ..models import ActionItem, ActionStatus, Finding, Obligation
from ..schemas import ActionOut, ActionUpdateIn
from ..services.review import ReviewError, update_action
from .serializers import action_out

router = APIRouter(prefix="/actions", tags=["actions"])


def _query():
    return select(ActionItem).options(
        selectinload(ActionItem.owner),
        selectinload(ActionItem.finding).selectinload(Finding.obligation).selectinload(Obligation.document),
    )


@router.get("", response_model=list[ActionOut])
def list_actions(
    owner_id: int | None = None,
    status: ActionStatus | None = None,
    include_drafts: bool = False,
    db: Session = Depends(get_db),
):
    """Owners' task list. Draft actions (finding not yet approved) are hidden unless include_drafts=true."""
    q = _query()
    if owner_id:
        q = q.where(ActionItem.owner_id == owner_id)
    if status:
        q = q.where(ActionItem.status == status)
    elif not include_drafts:
        q = q.where(ActionItem.status != ActionStatus.draft)
    actions = [action_out(a) for a in db.scalars(q)]
    actions.sort(key=lambda a: (a.due_date is None, a.due_date, a.id))
    return actions


@router.patch("/{action_id}", response_model=ActionOut,
              responses={403: {"description": "Not the owner or an officer"},
                         409: {"description": "Transition not allowed"}})
def patch_action(action_id: int, body: ActionUpdateIn, db: Session = Depends(get_db)):
    action = db.scalars(_query().where(ActionItem.id == action_id)).first()
    if action is None:
        raise HTTPException(status_code=404, detail="Action not found")
    try:
        update_action(db, action, ActionStatus(body.status), body.actor_id, body.comment)
    except ReviewError as e:
        db.rollback()
        raise HTTPException(status_code=e.status_code, detail=e.message)
    db.expire_all()
    return action_out(db.scalars(_query().where(ActionItem.id == action_id)).first())
