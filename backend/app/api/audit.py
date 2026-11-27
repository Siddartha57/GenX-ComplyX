"""Audit trail: browse and export. Read-only by design (the table is append-only)."""
import csv
import io
import json
from datetime import date, datetime, time, timezone

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ActorType, AuditLog
from ..schemas import AuditOut
from .deps import staff
from .paging import TOTAL_HEADER

router = APIRouter(prefix="/audit", tags=["audit"], dependencies=[Depends(staff)])


def _query(entity_code, entity_type, actor_type, action, date_from, date_to, search=None):
    q = select(AuditLog).order_by(AuditLog.id.desc())
    if search and search.strip():
        like = f"%{search.strip()}%"
        q = q.where(or_(AuditLog.entity_code.ilike(like), AuditLog.actor_name.ilike(like),
                        AuditLog.comment.ilike(like), AuditLog.action.ilike(like)))
    if entity_code:
        q = q.where(AuditLog.entity_code == entity_code)
    if entity_type:
        q = q.where(AuditLog.entity_type == entity_type)
    if actor_type:
        q = q.where(AuditLog.actor_type == actor_type)
    if action:
        q = q.where(AuditLog.action == action)
    if date_from:
        q = q.where(AuditLog.ts >= datetime.combine(date_from, time.min, tzinfo=timezone.utc))
    if date_to:
        q = q.where(AuditLog.ts <= datetime.combine(date_to, time.max, tzinfo=timezone.utc))
    return q


@router.get("", response_model=list[AuditOut])
def list_audit(
    response: Response,
    entity_code: str | None = None,
    entity_type: str | None = None,
    actor_type: ActorType | None = None,
    action: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    q: str | None = Query(None, max_length=200, description="Search entity, actor, action, comment"),
    limit: int = Query(200, ge=1, le=2000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """Newest first. Paged in the database (the trail grows with every AI step and decision);
    total matching rows in the X-Total-Count header."""
    base = _query(entity_code, entity_type, actor_type, action, date_from, date_to, q)
    response.headers[TOTAL_HEADER] = str(db.scalar(select(func.count()).select_from(base.order_by(None).subquery())))
    return db.scalars(base.limit(limit).offset(offset)).all()


@router.get("/export.csv", response_class=StreamingResponse)
def export_csv(
    entity_code: str | None = None,
    entity_type: str | None = None,
    actor_type: ActorType | None = None,
    action: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    q: str | None = Query(None, max_length=200),
    db: Session = Depends(get_db),
):
    """Exports ALL matching rows (not just one page)."""
    rows = db.scalars(_query(entity_code, entity_type, actor_type, action, date_from, date_to, q)).all()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "timestamp_utc", "actor_type", "actor", "action", "entity_type", "entity",
                "before", "after", "comment"])
    for r in rows:
        w.writerow([r.id, r.ts.isoformat(), r.actor_type.value, r.actor_name, r.action, r.entity_type,
                    r.entity_code, json.dumps(r.before, ensure_ascii=False) if r.before else "",
                    json.dumps(r.after, ensure_ascii=False) if r.after else "", r.comment])
    data = "﻿" + buf.getvalue()  # BOM so Excel opens UTF-8 (₹, §) correctly
    return StreamingResponse(iter([data]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": 'attachment; filename="complyx-audit-trail.csv"'})
