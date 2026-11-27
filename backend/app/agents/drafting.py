"""Drafting agent: for every gap / partial finding, draft an action item for the right owner,
with a proposed policy update shown as a redline (current text from the DB vs AI proposal).

Action items start as `draft`; they only reach owners once the officer approves the finding.
"""
from datetime import date, timedelta

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..llm import prompts
from ..llm.client import structured_call
from ..models import (
    ActionItem,
    ActionStatus,
    ActorType,
    Control,
    Coverage,
    Document,
    Finding,
    LinkTarget,
    Obligation,
    Policy,
    User,
    UserRole,
)
from ..services import audit
from ..services.codes import next_code
from .mapping import parse_policy_ref, policy_ref

AGENT = "Drafting Agent"
DEFAULT_DAYS = 30


class DraftedAction(BaseModel):
    finding_code: str
    title: str
    description: str
    owner_name: str
    policy_ref: str
    policy_proposed_text: str
    due_date: str


class DraftingResult(BaseModel):
    actions: list[DraftedAction]


def _open_findings(db: Session, doc: Document) -> list[Finding]:
    return list(db.scalars(
        select(Finding).join(Obligation).where(Obligation.document_id == doc.id,
                                               Finding.coverage != Coverage.covered)
        .options(selectinload(Finding.obligation), selectinload(Finding.links))
        .order_by(Finding.id)))


def _linked(db: Session, f: Finding) -> tuple[list[Policy], list[Control]]:
    pids = [l.target_id for l in f.links if l.target_type == LinkTarget.policy]
    cids = [l.target_id for l in f.links if l.target_type == LinkTarget.control]
    pols = list(db.scalars(select(Policy).where(Policy.id.in_(pids)).options(selectinload(Policy.owner))))
    ctrls = list(db.scalars(select(Control).where(Control.id.in_(cids)).options(selectinload(Control.owner))))
    return pols, ctrls


def draft_actions(db: Session, doc: Document, today: date | None = None) -> DraftingResult:
    today = today or date.today()
    owners = [u.name for u in db.scalars(select(User).where(
        User.role.in_([UserRole.owner, UserRole.officer]), User.is_active.is_(True)))]
    items = []
    for f in _open_findings(db, doc):
        pols, ctrls = _linked(db, f)
        ob = f.obligation
        items.append({
            "code": f.code, "coverage": f.coverage.value, "severity": f.severity.value,
            "clause_ref": ob.clause_ref, "due_date": ob.due_date.isoformat() if ob.due_date else "",
            "requirement": ob.requirement, "quote": ob.quote, "rationale": f.rationale,
            "regulator": doc.regulator,
            "policies": [{"ref": policy_ref(p), "text": p.text, "owner": p.owner.name if p.owner else ""}
                         for p in pols],
            "controls": [{"code": c.code, "name": c.name, "description": c.description,
                          "owner": c.owner.name if c.owner else ""} for c in ctrls],
        })
    if not items:
        return DraftingResult(actions=[])
    meta = {"title": doc.title, "regulator": doc.regulator, "ref_no": doc.ref_no}
    return structured_call(
        "drafting",
        system=prompts.DRAFTING_SYSTEM,
        prompt=prompts.drafting_prompt(meta, items, owners, today.isoformat()),
        schema=DraftingResult,
        mock_args={"findings": items},
    )


def _parse_date(value: str) -> date | None:
    try:
        return date.fromisoformat(value.strip()) if value and value.strip() else None
    except ValueError:
        return None


def store_actions(db: Session, doc: Document, result: DraftingResult, today: date | None = None) -> int:
    today = today or date.today()
    users = {u.name: u for u in db.scalars(select(User).where(User.is_active.is_(True)))}
    officer = next((u for u in users.values() if u.role == UserRole.officer), None)
    proposals = {}
    for a in result.actions:
        proposals.setdefault(a.finding_code.strip(), a)

    created = 0
    for f in _open_findings(db, doc):
        for old in list(f.actions):
            db.delete(old)
        db.flush()
        pols, ctrls = _linked(db, f)
        ob = f.obligation
        notes = []
        a = proposals.get(f.code)
        if a is None:
            notes.append("No AI draft returned - placeholder action created for the officer to complete")
            a = DraftedAction(finding_code=f.code, title=f"Address {f.coverage.value}: {ob.requirement[:70]}",
                              description=f"{ob.requirement} (Source: {doc.regulator} clause {ob.clause_ref}.) "
                                          f"{f.rationale}",
                              owner_name="", policy_ref="", policy_proposed_text="", due_date="")

        # owner must be a real user: AI choice -> control owner -> policy owner -> compliance officer
        owner = users.get(a.owner_name.strip())
        if owner is None:
            owner = next((c.owner for c in ctrls if c.owner and c.owner.is_active), None) or \
                    next((p.owner for p in pols if p.owner and p.owner.is_active), None) or officer
            if a.owner_name:
                notes.append(f"Unknown owner '{a.owner_name}' replaced with {owner.name if owner else 'none'}")

        # redline: current text always comes from the DB, never from the AI
        target = None
        if key := parse_policy_ref(a.policy_ref or ""):
            target = db.scalar(select(Policy).where(Policy.code == key[0], Policy.section_ref == key[1]))
            if target is None:
                notes.append(f"Ignored unknown policy reference '{a.policy_ref}'")
        proposed = a.policy_proposed_text.strip() if target else ""
        if target and proposed == target.text.strip():
            proposed = ""
            notes.append("Proposed policy text was identical to current text - no redline")

        due = _parse_date(a.due_date)
        if ob.due_date and (due is None or due > ob.due_date):
            if due is not None:
                notes.append(f"Due date moved from {due} to the obligation deadline {ob.due_date}")
            due = ob.due_date
        due = due or today + timedelta(days=DEFAULT_DAYS)

        action = ActionItem(
            code=next_code(db, ActionItem, "ACT"),
            finding=f,  # via relationship so f.actions is in sync immediately
            owner_id=owner.id if owner else None,
            title=a.title.strip()[:300],
            description=a.description.strip(),
            policy_code=policy_ref(target) if target else "",
            policy_current_text=target.text if target else "",
            policy_proposed_text=proposed,
            due_date=due,
            status=ActionStatus.draft,
        )
        db.add(action)
        db.flush()
        created += 1
        audit.log(db, actor_type=ActorType.ai, actor_name=AGENT, action="drafted",
                  entity_type="action", entity_code=action.code,
                  after={"finding": f.code, "title": action.title, "owner": owner.name if owner else None,
                         "policy": action.policy_code, "due_date": action.due_date,
                         "has_redline": bool(proposed), "status": action.status},
                  comment="; ".join(notes))
    return created
