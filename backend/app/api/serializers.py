"""ORM -> API schema conversion shared by the findings, actions and dashboard endpoints."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..agents.mapping import policy_ref
from ..models import ActionItem, ActionStatus, Control, Finding, LinkTarget, Obligation, Policy
from ..schemas import (
    ActionOut,
    ClauseRef,
    ControlOut,
    DocumentBrief,
    FindingDetail,
    FindingListItem,
    ObligationDetail,
    PolicySectionLink,
    UserOut,
)

ACTIVE_ACTION = (ActionStatus.open, ActionStatus.in_progress)


def finding_query():
    """Finding with everything the list/detail views need, loaded in a few queries."""
    return select(Finding).options(
        selectinload(Finding.obligation).selectinload(Obligation.document),
        selectinload(Finding.obligation).selectinload(Obligation.clause),
        selectinload(Finding.actions).selectinload(ActionItem.owner),
        selectinload(Finding.links),
        selectinload(Finding.reviewer),
    )


def action_out(a: ActionItem, today: date | None = None) -> ActionOut:
    today = today or date.today()
    f, ob = a.finding, a.finding.obligation
    return ActionOut(
        id=a.id, code=a.code, finding_id=f.id, finding_code=f.code, title=a.title,
        description=a.description, owner=UserOut.model_validate(a.owner) if a.owner else None,
        status=a.status, due_date=a.due_date,
        is_overdue=bool(a.due_date and a.due_date < today and a.status in ACTIVE_ACTION),
        severity=f.severity, regulator=ob.document.regulator, document_code=ob.document.code,
        clause_ref=ob.clause_ref, policy_code=a.policy_code, policy_current_text=a.policy_current_text,
        policy_proposed_text=a.policy_proposed_text, updated_at=a.updated_at,
    )


def finding_item(f: Finding) -> FindingListItem:
    ob = f.obligation
    return FindingListItem(
        id=f.id, code=f.code, obligation_code=ob.code, requirement=ob.requirement,
        document=DocumentBrief.model_validate(ob.document), clause_ref=ob.clause_ref,
        coverage=f.coverage, severity=f.severity, confidence=f.confidence,
        citation_verified=ob.citation_verified, review_status=f.review_status,
        due_date=ob.due_date, action_count=len(f.actions), created_at=f.created_at,
    )


def finding_detail(db: Session, f: Finding) -> FindingDetail:
    ob = f.obligation
    pids = [l.target_id for l in f.links if l.target_type == LinkTarget.policy]
    cids = [l.target_id for l in f.links if l.target_type == LinkTarget.control]
    policies = db.scalars(select(Policy).where(Policy.id.in_(pids)).options(selectinload(Policy.owner))).all()
    controls = db.scalars(select(Control).where(Control.id.in_(cids)).options(selectinload(Control.owner))).all()
    return FindingDetail(
        **finding_item(f).model_dump(),
        obligation=ObligationDetail.model_validate(ob),
        clause=ClauseRef(id=ob.clause.id if ob.clause else None, clause_ref=ob.clause_ref,
                         text=ob.clause.text if ob.clause else ""),
        rationale=f.rationale,
        policies=[PolicySectionLink(id=p.id, ref=policy_ref(p), code=p.code, title=p.title,
                                    section_title=p.section_title, text=p.text, approved=p.approved,
                                    owner=UserOut.model_validate(p.owner) if p.owner else None)
                  for p in policies],
        controls=[ControlOut.model_validate(c) for c in controls],
        actions=[action_out(a) for a in sorted(f.actions, key=lambda a: a.id)],
        reviewer=UserOut.model_validate(f.reviewer) if f.reviewer else None,
        reviewer_comment=f.reviewer_comment, reviewed_at=f.reviewed_at,
        original_ai_output=f.original_ai_output or {},
    )
