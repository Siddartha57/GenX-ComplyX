"""Review queue: list findings, open one, approve / edit / reject it."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Coverage, Document, Finding, Obligation, ReviewStatus, Severity, User
from ..schemas import FindingDetail, FindingListItem, ReviewIn
from ..services.review import ReviewError, review_finding
from .deps import officer_only, staff
from .paging import Page
from .serializers import finding_detail, finding_item, finding_query

router = APIRouter(prefix="/findings", tags=["review"], dependencies=[Depends(staff)])

_SEVERITY_RANK = {Severity.critical: 0, Severity.high: 1, Severity.medium: 2, Severity.low: 3}


@router.get("", response_model=list[FindingListItem])
def list_findings(
    response: Response,
    review_status: ReviewStatus | None = None,
    severity: Severity | None = None,
    coverage: Coverage | None = None,
    regulator: str | None = None,
    document_id: int | None = None,
    q: str | None = Query(None, max_length=200, description="Search code, requirement, clause, circular"),
    page: Page = Depends(),
    db: Session = Depends(get_db),
):
    """Review queue. Sorted: pending first, then most severe, then earliest due date.
    Paginated with limit/offset; total in the X-Total-Count header."""
    query = finding_query().join(Finding.obligation).join(Obligation.document)
    if review_status:
        query = query.where(Finding.review_status == review_status)
    if severity:
        query = query.where(Finding.severity == severity)
    if coverage:
        query = query.where(Finding.coverage == coverage)
    if regulator:
        query = query.where(Document.regulator == regulator)
    if document_id:
        query = query.where(Obligation.document_id == document_id)
    items = [finding_item(f) for f in db.scalars(query).unique()]
    if q and q.strip():
        needle = q.strip().lower()
        items = [f for f in items if needle in " ".join(
            [f.code, f.obligation_code, f.requirement, f.clause_ref, f.document.code, f.document.title,
             f.document.regulator]).lower()]
    items.sort(key=lambda f: (f.review_status != ReviewStatus.pending_review, _SEVERITY_RANK[f.severity],
                              f.due_date or date.max, f.id))
    return page.apply(items, response)


def _get(db: Session, finding_id: int) -> Finding:
    f = db.scalars(finding_query().where(Finding.id == finding_id)).first()
    if f is None:
        raise HTTPException(status_code=404, detail="Finding not found")
    return f


@router.get("/{finding_id}", response_model=FindingDetail)
def get_finding(finding_id: int, db: Session = Depends(get_db)):
    """Everything the review panel shows: source clause, mapping, gap analysis, draft actions."""
    return finding_detail(db, _get(db, finding_id))


@router.post("/{finding_id}/review", response_model=FindingDetail,
             responses={403: {"description": "Reviewer is not a compliance officer"},
                        409: {"description": "Finding already reviewed"},
                        422: {"description": "Missing comment / invalid edits"}})
def review(finding_id: int, body: ReviewIn, db: Session = Depends(get_db),
           officer: User = Depends(officer_only)):
    """Compliance officer decision: approve, edit (and approve) or reject."""
    finding = _get(db, finding_id)
    try:
        review_finding(db, finding, body, officer)
    except ReviewError as e:
        db.rollback()
        raise HTTPException(status_code=e.status_code, detail=e.message)
    db.expire_all()
    return finding_detail(db, _get(db, finding_id))
