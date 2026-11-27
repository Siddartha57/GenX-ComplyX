"""Compliance-officer decisions on findings, and owner updates on action items.

Rules
- The acting user is the logged-in user (from the JWT), never a value in the request body.
- Only a user with role `officer` may review. A decision is final (pending_review only).
- approve        -> finding `approved`, its draft actions become `open` (visible to owners)
- edit (approve) -> officer's changes applied, finding `edited`, draft actions become `open`
- reject         -> comment required, finding `rejected`, draft actions become `cancelled`
- Action status: only the action's owner or an officer may change it, and only between
  open / in_progress / done; draft and cancelled actions are locked.
Every change writes an audit entry with exact before/after values.
"""
from sqlalchemy.orm import Session

from ..models import (
    ActionItem,
    ActionStatus,
    ActorType,
    Finding,
    ReviewStatus,
    User,
    UserRole,
    utcnow,
)
from ..schemas import FindingEdits, ReviewIn
from . import audit
from .codes import write_lock


class ReviewError(Exception):
    def __init__(self, status_code: int, message: str):
        self.status_code, self.message = status_code, message
        super().__init__(message)


_FINDING_FIELDS = ("coverage", "severity", "rationale")
_ACTION_FIELDS = ("owner_id", "title", "description", "due_date", "policy_proposed_text")


def _snapshot(obj, fields) -> dict:
    return {f: getattr(obj, f) for f in fields}


def _diff(before: dict, after: dict) -> tuple[dict, dict]:
    changed = [k for k in after if before.get(k) != after[k]]
    return {k: before.get(k) for k in changed}, {k: after[k] for k in changed}


def _apply_edits(db: Session, finding: Finding, edits: FindingEdits, reviewer: User) -> int:
    """Apply officer edits; returns how many fields changed."""
    changes = 0
    before = _snapshot(finding, _FINDING_FIELDS)
    for field in _FINDING_FIELDS:
        value = getattr(edits, field)
        if value is not None:
            setattr(finding, field, value.strip() if isinstance(value, str) else value)
    b, a = _diff(before, _snapshot(finding, _FINDING_FIELDS))
    changes += len(a)
    if a:
        audit.log(db, actor_type=ActorType.human, actor_name=reviewer.name, action="edited",
                  entity_type="finding", entity_code=finding.code, before=b, after=a)

    actions = {x.id: x for x in finding.actions}
    for e in edits.actions:
        action = actions.get(e.id)
        if action is None:
            raise ReviewError(422, f"Action {e.id} does not belong to finding {finding.code}")
        if e.owner_id is not None:
            owner = db.get(User, e.owner_id)
            if owner is None or not owner.is_active or owner.role not in (UserRole.owner, UserRole.officer):
                raise ReviewError(422, f"User {e.owner_id} cannot own action items")
        before = _snapshot(action, _ACTION_FIELDS)
        for field in _ACTION_FIELDS:
            value = getattr(e, field)
            if value is not None:
                setattr(action, field, value.strip() if isinstance(value, str) else value)
        b, a = _diff(before, _snapshot(action, _ACTION_FIELDS))
        changes += len(a)
        if a:
            audit.log(db, actor_type=ActorType.human, actor_name=reviewer.name, action="edited",
                      entity_type="action", entity_code=action.code, before=b, after=a)
    return changes


def review_finding(db: Session, finding: Finding, body: ReviewIn, reviewer: User) -> Finding:
    with write_lock:  # two officers clicking at once: the second sees the decision already made
        db.refresh(finding)
        if reviewer.role != UserRole.officer:
            raise ReviewError(403, "Only a compliance officer can review findings")
        if finding.review_status != ReviewStatus.pending_review:
            raise ReviewError(409, f"Finding {finding.code} was already {finding.review_status.value}")
        comment = body.comment.strip()
        if body.decision == "reject" and not comment:
            raise ReviewError(422, "A comment is required when rejecting a finding")

        before_status = finding.review_status
        if body.decision == "edit":
            if body.edits is None or _apply_edits(db, finding, body.edits, reviewer) == 0:
                raise ReviewError(422, "No changes were made - use 'approve' instead")
            finding.review_status = ReviewStatus.edited
        elif body.decision == "approve":
            finding.review_status = ReviewStatus.approved
        else:
            finding.review_status = ReviewStatus.rejected

        finding.reviewer_id, finding.reviewer_comment, finding.reviewed_at = reviewer.id, comment, utcnow()
        audit.log(db, actor_type=ActorType.human, actor_name=reviewer.name,
                  action="rejected" if body.decision == "reject" else "approved",
                  entity_type="finding", entity_code=finding.code,
                  before={"review_status": before_status},
                  after={"review_status": finding.review_status, "severity": finding.severity,
                         "coverage": finding.coverage},
                  comment=comment)

        new_status = ActionStatus.cancelled if body.decision == "reject" else ActionStatus.open
        for action in finding.actions:
            if action.status == ActionStatus.draft:
                action.status = new_status
                audit.log(db, actor_type=ActorType.human, actor_name=reviewer.name,
                          action="cancelled" if new_status == ActionStatus.cancelled else "assigned",
                          entity_type="action", entity_code=action.code,
                          before={"status": ActionStatus.draft},
                          after={"status": new_status, "owner": action.owner.name if action.owner else None},
                          comment=f"Finding {finding.code} {finding.review_status.value}")
        db.commit()
        return finding


_ALLOWED = {
    ActionStatus.open: {ActionStatus.in_progress, ActionStatus.done},
    ActionStatus.in_progress: {ActionStatus.open, ActionStatus.done},
    ActionStatus.done: {ActionStatus.in_progress},     # re-open if evidence was insufficient
}


def update_action(db: Session, action: ActionItem, status: ActionStatus, actor: User, comment: str) -> ActionItem:
    with write_lock:
        db.refresh(action)
        if actor.role != UserRole.officer and actor.id != action.owner_id:
            raise ReviewError(403, "Only the action's owner or a compliance officer can update it")
        if action.status in (ActionStatus.draft, ActionStatus.cancelled):
            reason = "is waiting for officer approval" if action.status == ActionStatus.draft else "was cancelled"
            raise ReviewError(409, f"Action {action.code} {reason} and cannot be updated")
        if status == action.status:
            raise ReviewError(409, f"Action {action.code} is already {status.value}")
        if status not in _ALLOWED[action.status]:
            raise ReviewError(409, f"Cannot move action from {action.status.value} to {status.value}")
        before = action.status
        action.status = status
        audit.log(db, actor_type=ActorType.human, actor_name=actor.name, action="status_changed",
                  entity_type="action", entity_code=action.code,
                  before={"status": before}, after={"status": status}, comment=comment.strip())
        db.commit()
        return action
