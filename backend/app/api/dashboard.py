"""Compliance dashboard metrics.

Definitions (also shown in the README):
- open obligation   : finding not rejected, not "covered", and not all of its actions done
- pending review    : finding awaiting the compliance officer
- critical gap      : open obligation with severity critical
- overdue action    : open / in-progress action past its due date
- due next 30 days  : open obligations whose next deadline falls within the next 30 days (not overdue)
"""
from collections import Counter
from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..db import get_db
from ..models import ActionItem, ActionStatus, Coverage, Document, Finding, Obligation, ReviewStatus
from ..schemas import DashboardOut, DeadlineItem, DocumentOut
from .deps import staff
from .documents import _counts
from .serializers import ACTIVE_ACTION, finding_query

router = APIRouter(tags=["dashboard"], dependencies=[Depends(staff)])


def _is_open(f: Finding) -> bool:
    if f.review_status == ReviewStatus.rejected or f.coverage == Coverage.covered:
        return False
    live = [a for a in f.actions if a.status != ActionStatus.cancelled]
    return not live or any(a.status != ActionStatus.done for a in live)


def _next_deadline(f: Finding) -> tuple[date | None, str, str | None]:
    """-> (due date, status label, owner) for the finding's next piece of work."""
    if f.review_status == ReviewStatus.pending_review:
        owner = next((a.owner.name for a in f.actions if a.owner), None)
        return f.obligation.due_date, "pending_review", owner
    active = sorted((a for a in f.actions if a.status in ACTIVE_ACTION and a.due_date),
                    key=lambda a: a.due_date)
    if active:
        return active[0].due_date, active[0].status.value, active[0].owner.name if active[0].owner else None
    return f.obligation.due_date, f.review_status.value, None


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(db: Session = Depends(get_db)):
    today = date.today()
    findings = list(db.scalars(finding_query()).unique())
    open_findings = [f for f in findings if _is_open(f)]
    actions = db.scalars(select(ActionItem)).all()

    deadlines = []
    for f in open_findings:
        due, status, owner = _next_deadline(f)
        if due is None:
            continue
        deadlines.append(DeadlineItem(
            finding_id=f.id, finding_code=f.code, obligation_code=f.obligation.code,
            requirement=f.obligation.requirement, regulator=f.obligation.document.regulator,
            document_code=f.obligation.document.code, severity=f.severity, owner=owner,
            due_date=due, days_left=(due - today).days, status=status))
    deadlines.sort(key=lambda d: (d.due_date, d.finding_id))

    docs = db.scalars(select(Document).order_by(Document.id.desc()).limit(5).options(
        selectinload(Document.clauses),
        selectinload(Document.obligations).selectinload(Obligation.finding))).all()

    return DashboardOut(
        today=today,
        open_obligations=len(open_findings),
        pending_review=sum(f.review_status == ReviewStatus.pending_review for f in findings),
        critical_gaps=sum(f.severity.value == "critical" for f in open_findings),
        overdue_actions=sum(a.status in ACTIVE_ACTION and a.due_date is not None and a.due_date < today
                            for a in actions),
        due_next_30_days=sum(0 <= d.days_left <= 30 for d in deadlines),
        by_severity=dict(Counter(f.severity.value for f in open_findings)),
        by_coverage=dict(Counter(f.coverage.value for f in findings
                                 if f.review_status != ReviewStatus.rejected)),
        by_regulator=dict(Counter(f.obligation.document.regulator for f in open_findings)),
        actions_by_status=dict(Counter(a.status.value for a in actions)),
        upcoming_deadlines=deadlines[:10],
        recent_documents=[DocumentOut.model_validate(d).model_copy(update=_counts(d)) for d in docs],
    )
