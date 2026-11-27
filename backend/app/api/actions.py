"""Action items for control / policy owners."""
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..db import get_db
from ..models import ActionItem, ActionStatus, Finding, Obligation, User, UserRole
from ..schemas import ActionOut, ActionUpdateIn
from ..services.review import ReviewError, update_action
from .deps import staff
from .paging import Page
from .serializers import action_out

router = APIRouter(prefix="/actions", tags=["actions"])


def _query():
    return select(ActionItem).options(
        selectinload(ActionItem.owner),
        selectinload(ActionItem.finding).selectinload(Finding.obligation).selectinload(Obligation.document),
    )


@router.get("", response_model=list[ActionOut])
def list_actions(
    response: Response,
    owner_id: int | None = None,
    status: ActionStatus | None = None,
    include_drafts: bool = False,
    q: str | None = Query(None, max_length=200, description="Search code, title, finding, clause"),
    page: Page = Depends(),
    db: Session = Depends(get_db),
    user: User = Depends(staff),
):
    """Owners' task list, earliest due first. Draft actions (finding not yet approved) are hidden
    unless include_drafts=true. Control owners only ever see their own actions.
    Paginated with limit/offset; total in the X-Total-Count header."""
    if user.role == UserRole.owner:
        owner_id = user.id
    query = _query()
    if owner_id:
        query = query.where(ActionItem.owner_id == owner_id)
    if status:
        query = query.where(ActionItem.status == status)
    elif not include_drafts:
        query = query.where(ActionItem.status != ActionStatus.draft)
    actions = [action_out(a) for a in db.scalars(query)]
    if q and q.strip():
        needle = q.strip().lower()
        actions = [a for a in actions if needle in
                   f"{a.code} {a.title} {a.finding_code} {a.clause_ref} {a.regulator}".lower()]
    actions.sort(key=lambda a: (a.due_date is None, a.due_date, a.id))
    return page.apply(actions, response)


@router.patch("/{action_id}", response_model=ActionOut,
              responses={403: {"description": "Not the owner or an officer"},
                         409: {"description": "Transition not allowed"}})
def patch_action(action_id: int, body: ActionUpdateIn, db: Session = Depends(get_db),
                 user: User = Depends(staff)):
    action = db.scalars(_query().where(ActionItem.id == action_id)).first()
    if action is None:
        raise HTTPException(status_code=404, detail="Action not found")
    try:
        update_action(db, action, ActionStatus(body.status), user, body.comment)
    except ReviewError as e:
        db.rollback()
        raise HTTPException(status_code=e.status_code, detail=e.message)
    db.expire_all()
    return action_out(db.scalars(_query().where(ActionItem.id == action_id)).first())
