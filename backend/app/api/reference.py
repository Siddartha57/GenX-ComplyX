"""Reference data: seeding, users, policy handbook, control register."""
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..config import get_settings
from ..db import get_db
from ..models import Control, FindingLink, LinkTarget, Policy, User, UserRole
from ..schemas import ControlOut, PolicyOut, PolicySectionOut, SeedResult, UserOut
from ..services.seed import SeedError, seed_all

router = APIRouter(tags=["reference data"])


def _link_counts(db: Session, target: LinkTarget) -> dict[int, int]:
    rows = db.execute(
        select(FindingLink.target_id, func.count())
        .where(FindingLink.target_type == target)
        .group_by(FindingLink.target_id)
    )
    return dict(rows.all())


@router.post("/seed", response_model=SeedResult)
def seed(db: Session = Depends(get_db)):
    """Load users, the policy handbook and the control register. Safe to call repeatedly."""
    try:
        return seed_all(db, get_settings().data_dir)
    except (SeedError, FileNotFoundError) as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/users", response_model=list[UserOut])
def list_users(role: UserRole | None = None, db: Session = Depends(get_db)):
    q = select(User).order_by(User.id)
    if role:
        q = q.where(User.role == role)
    return db.scalars(q).all()


@router.get("/policies", response_model=list[PolicyOut])
def list_policies(db: Session = Depends(get_db)):
    """Policy handbook grouped by policy code, sections in handbook order."""
    rows = db.scalars(select(Policy).options(selectinload(Policy.owner)).order_by(Policy.id)).all()
    counts = _link_counts(db, LinkTarget.policy)
    grouped: dict[str, list[Policy]] = defaultdict(list)
    for r in rows:
        grouped[r.code].append(r)

    out = []
    for code, sections in grouped.items():
        first = sections[0]
        secs = [PolicySectionOut(id=s.id, section_ref=s.section_ref, section_title=s.section_title,
                                 text=s.text, linked_findings=counts.get(s.id, 0)) for s in sections]
        out.append(PolicyOut(
            code=code, title=first.title,
            owner=UserOut.model_validate(first.owner) if first.owner else None,
            version=first.version, approved=first.approved,
            linked_findings=sum(s.linked_findings for s in secs), sections=secs,
        ))
    return out


@router.get("/controls", response_model=list[ControlOut])
def list_controls(db: Session = Depends(get_db)):
    rows = db.scalars(select(Control).options(selectinload(Control.owner)).order_by(Control.code)).all()
    counts = _link_counts(db, LinkTarget.control)
    result = []
    for c in rows:
        item = ControlOut.model_validate(c)
        item.linked_findings = counts.get(c.id, 0)
        result.append(item)
    return result
