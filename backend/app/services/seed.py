"""Load reference data: demo users (with logins), the policy handbook (Markdown) and the control register (xlsx).

Idempotent: re-running updates existing rows in place (matched by name / code) and
removes policy sections or controls that were deleted from the source files, unless
a finding already links to them (those are kept so traceability is never broken).
"""
import re
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Control, FindingLink, LinkTarget, Policy, User, UserRole
from .auth import hash_password

# Demo accounts: (name, role, department, username, demo password).
# Created automatically when the API starts, so there is always someone who can log in.
# The passwords are for the local demo only and are listed on the login page
# (SHOW_DEMO_ACCOUNTS=false hides them).
USERS = [
    ("Priya Menon", UserRole.officer, "Compliance", "priya", "Priya@123"),
    ("Rahul Verma", UserRole.owner, "IT Security", "rahul", "Rahul@123"),
    ("Anita Rao", UserRole.owner, "KYC Operations", "anita", "Anita@123"),
    ("Suresh Iyer", UserRole.owner, "Data Protection Office", "suresh", "Suresh@123"),
    ("Meera Shah", UserRole.owner, "Risk & Audit", "meera", "Meera@123"),
    ("Karan Mehta", UserRole.employee, "Retail Banking", "karan", "Karan@123"),
]


def ensure_demo_users(db: Session) -> int:
    """Create missing demo accounts. Existing accounts keep their role, department and
    password (an officer may have changed them); older rows without a login get one."""
    by_name = {u.name: u for u in db.scalars(select(User))}
    taken = {u.username for u in by_name.values() if u.username}
    created = 0
    for name, role, dept, username, password in USERS:
        u = by_name.get(name)
        if u is None:
            if username in taken:      # an officer created someone else with this username
                continue
            u = User(name=name, role=role, department=dept)
            db.add(u)
            created += 1
        if not u.username and username not in taken:
            u.username = username
            taken.add(username)
        if not u.password_hash:
            u.password_hash = hash_password(password)
    db.commit()
    return created

CONTROL_COLUMNS = {
    "control id": "code", "control name": "name", "description": "description",
    "owner": "owner", "system": "system", "frequency": "frequency", "linked policy": "policy_code",
}


class SeedError(ValueError):
    """Raised when a source file is malformed (reported to the API caller as 400)."""


# ---------------------------------------------------------------- parsing
@dataclass
class ParsedSection:
    section_ref: str
    section_title: str
    text: str


@dataclass
class ParsedPolicy:
    code: str
    title: str
    owner: str
    version: str
    approved: bool
    sections: list[ParsedSection] = field(default_factory=list)


_POLICY_H = re.compile(r"^#\s+(?P<code>[A-Z]+-POL-\d+)\s*\|\s*(?P<title>.+)$")
_META = re.compile(r"^Owner:\s*(?P<owner>.+?)\s*\|\s*Version:\s*(?P<ver>\S+)\s*\|\s*Status:\s*(?P<status>Approved|Draft)\s*$", re.I)
_SECTION_H = re.compile(r"^##\s+(?P<ref>[\w.]+)\s*\|\s*(?P<title>.+)$")


def parse_handbook(path: Path) -> list[ParsedPolicy]:
    text = re.sub(r"<!--.*?-->", "", path.read_text(encoding="utf-8"), flags=re.S)
    policies: list[ParsedPolicy] = []
    body: list[str] = []

    def flush_body():
        if policies and policies[-1].sections and body:
            sec = policies[-1].sections[-1]
            sec.text = " ".join(" ".join(body).split())
        body.clear()

    lines = text.splitlines()
    for i, raw in enumerate(lines):
        line = raw.strip()
        if m := _POLICY_H.match(line):
            flush_body()
            meta = _META.match(lines[i + 1].strip()) if i + 1 < len(lines) else None
            if not meta:
                raise SeedError(f"Policy {m['code']}: line after heading must be 'Owner: .. | Version: .. | Status: ..'")
            policies.append(ParsedPolicy(m["code"], m["title"].strip(), meta["owner"].strip(),
                                         meta["ver"], meta["status"].lower() == "approved"))
        elif _META.match(line):
            continue
        elif m := _SECTION_H.match(line):
            flush_body()
            if not policies:
                raise SeedError(f"Section {m['ref']} appears before any policy heading")
            policies[-1].sections.append(ParsedSection(m["ref"], m["title"].strip(), ""))
        elif line:
            body.append(line)
    flush_body()

    for p in policies:
        if not p.sections:
            raise SeedError(f"Policy {p.code} has no sections")
        for s in p.sections:
            if not s.text:
                raise SeedError(f"Policy {p.code} section {s.section_ref} has no text")
    if not policies:
        raise SeedError("No policies found in handbook")
    return policies


def parse_control_register(path: Path) -> list[dict[str, str]]:
    ws = load_workbook(path, read_only=True, data_only=True).active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        raise SeedError("Control register is empty")
    header = [str(h or "").strip().lower() for h in rows[0]]
    missing = set(CONTROL_COLUMNS) - set(header)
    if missing:
        raise SeedError(f"Control register missing columns: {sorted(missing)}")
    idx = {CONTROL_COLUMNS[h]: i for i, h in enumerate(header) if h in CONTROL_COLUMNS}
    controls = []
    for r in rows[1:]:
        if not r or not r[idx["code"]]:
            continue  # skip blank rows
        controls.append({k: str(r[i] or "").strip() for k, i in idx.items()})
    return controls


# ---------------------------------------------------------------- loading
def _linked_ids(db: Session, target: LinkTarget) -> set[int]:
    return set(db.scalars(select(FindingLink.target_id).where(FindingLink.target_type == target)))


def seed_all(db: Session, data_dir: Path) -> dict[str, int]:
    handbook = parse_handbook(data_dir / "policy_handbook.md")
    controls = parse_control_register(data_dir / "control_register.xlsx")

    # users
    ensure_demo_users(db)
    users = {u.name: u for u in db.scalars(select(User))}

    def owner_id(name: str, where: str) -> int:
        if name not in users:
            raise SeedError(f"{where}: owner '{name}' is not a known user ({', '.join(users)})")
        return users[name].id

    # policies (one row per section)
    existing = {(p.code, p.section_ref): p for p in db.scalars(select(Policy))}
    seen: set[tuple[str, str]] = set()
    for pol in handbook:
        oid = owner_id(pol.owner, f"Policy {pol.code}")
        for sec in pol.sections:
            key = (pol.code, sec.section_ref)
            row = existing.get(key) or Policy(code=pol.code, section_ref=sec.section_ref)
            row.title, row.section_title, row.text = pol.title, sec.section_title, sec.text
            row.owner_id, row.version, row.approved = oid, pol.version, pol.approved
            db.add(row)
            seen.add(key)
    linked = _linked_ids(db, LinkTarget.policy)
    for key, row in existing.items():
        if key not in seen and row.id not in linked:
            db.delete(row)

    # controls
    existing_c = {c.code: c for c in db.scalars(select(Control))}
    seen_c: set[str] = set()
    for c in controls:
        row = existing_c.get(c["code"]) or Control(code=c["code"])
        row.name, row.description = c["name"], c["description"]
        row.owner_id = owner_id(c["owner"], f"Control {c['code']}")
        row.system, row.frequency, row.policy_code = c["system"], c["frequency"], c["policy_code"]
        db.add(row)
        seen_c.add(c["code"])
    linked_c = _linked_ids(db, LinkTarget.control)
    for code, row in existing_c.items():
        if code not in seen_c and row.id not in linked_c:
            db.delete(row)

    db.commit()
    return {
        "users": len(USERS),
        "policies": len(handbook),
        "policy_sections": sum(len(p.sections) for p in handbook),
        "controls": len(controls),
    }
