"""Deterministic offline stand-in for the LLM (LLM_MODE=mock).

Each task returns a plain dict shaped like that task's Pydantic schema. The heuristics are
simple but honest: quotes are always real sentences from the circular, so the rest of the
pipeline (citation check, mapping, review, audit) behaves exactly as with the real model.
"""
import re
from datetime import date, datetime, timedelta

_MODAL = re.compile(r"\b(shall not|shall|must not|must|is required to|are required to)\b", re.I)
_NOT_OBLIGATION = re.compile(r"\bshall (?:also )?(?:apply|come into (?:force|effect))\b", re.I)
_FROM_ISSUE = re.compile(r"(?:come into|comes into) (?:force|effect) from the date of this circular", re.I)
_RIGHT = re.compile(r"\bshall have the right to\b", re.I)
_DEADLINE = re.compile(
    r"(within \d+ (?:hours?|days?|months?|years?)[^.,;]*"
    r"|within one month[^.,;]*"
    r"|at least (?:once|twice)[^.,;]*"
    r"|for a (?:rolling )?period of[^.,;]*"
    r"|before the effective date"
    r"|at any time)", re.I)
_EFFECTIVE = re.compile(r"with effect from (\d{1,2} [A-Z][a-z]+ \d{4})")
_RELATIVE = re.compile(r"within (\d+) days from the date of this circular", re.I)


def run(task: str, **kwargs) -> dict:
    handlers = {"extraction": extraction}
    if task not in handlers:
        raise ValueError(f"No mock for task '{task}'")
    return handlers[task](**kwargs)


# ---------------------------------------------------------------- extraction
def _sentences(clause_text: str) -> list[str]:
    body = clause_text.split("\n", 1)[1] if "\n" in clause_text else clause_text
    body = " ".join(body.split())
    return [s.strip() for s in re.split(r"(?<=[.;])\s+(?=[A-Z])", body) if s.strip()]


def _actor(before_modal: str) -> str:
    subject = before_modal.split(",")[-1].strip()
    subject = re.sub(r"^(?:the|a|an|every|all)\s+", "", subject, flags=re.I).strip()
    if re.search(r"\bREs?\b|Regulated Entit", subject):
        return "Regulated Entity"
    if "Data Fiduciary" in subject:
        return "Data Fiduciary"
    return subject[:1].upper() + subject[1:] if subject else "Regulated Entity"


def _compliance_date(meta: dict, clauses: list[tuple[str, str]]) -> date | None:
    text = " ".join(t for _, t in clauses)
    issue = date.fromisoformat(meta["issue_date"]) if meta.get("issue_date") else None
    if (m := _RELATIVE.search(text)) and issue:
        return issue + timedelta(days=int(m.group(1)))
    if m := _EFFECTIVE.search(text):
        try:
            return datetime.strptime(m.group(1), "%d %B %Y").date()
        except ValueError:
            return None
    if _FROM_ISSUE.search(text) and issue:
        return issue
    return None


def extraction(meta: dict, clauses: list[tuple[str, str]]) -> dict:
    due = _compliance_date(meta, clauses)
    # Who the circular regulates - used for rights and passive sentences ("a report shall be furnished")
    party = "Data Fiduciary" if any("Data Fiduciary" in t for _, t in clauses) else "Regulated Entity"
    obligations = []
    for ref, text in clauses:
        for sentence in _sentences(text):
            m = _MODAL.search(sentence)
            if not m or _NOT_OBLIGATION.search(sentence):
                continue
            if _RIGHT.search(sentence):
                actor = party
                requirement = "Enable this right: " + sentence
            elif sentence[m.end():].lstrip().lower().startswith("be "):
                actor = party
                requirement = "Ensure that: " + sentence
            else:
                actor = _actor(sentence[: m.start()])
                rest = sentence[m.end():].strip().rstrip(".")
                prefix = "Do not " if "not" in m.group(1).lower() else ""
                requirement = (prefix + rest) if prefix else rest[:1].upper() + rest[1:]
            deadline = _DEADLINE.search(sentence)
            known_actor = actor in ("Regulated Entity", "Data Fiduciary")
            obligations.append({
                "clause_ref": ref,
                "quote": sentence,
                "requirement": requirement + ("" if requirement.endswith(".") else "."),
                "actor": actor,
                "deadline_text": deadline.group(1).strip() if deadline else "",
                "due_date": due.isoformat() if due else "",
                "confidence": 0.8 if known_actor else 0.65,
                "plain_summary": f"{actor} must {requirement[:1].lower()}{requirement[1:]}".rstrip(".") + ".",
            })

    title = meta.get("title") or "this circular"
    summary = [f"{len(obligations)} obligations identified in '{title}'."]
    if due:
        summary.append(f"Compliance is required by {due.strftime('%d-%b-%Y')}.")
    summary += [o["plain_summary"] for o in obligations[:2]]
    return {"summary": summary, "obligations": obligations}
