"""Deterministic offline stand-in for the LLM (LLM_MODE=mock).

Each task returns a plain dict shaped like that task's Pydantic schema. The heuristics are
simple but honest: quotes are always real sentences from the circular, so the rest of the
pipeline (citation check, mapping, review, audit) behaves exactly as with the real model.
"""
import re
from datetime import date, datetime, timedelta

from ..services.severity import is_reporting_obligation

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
    handlers = {"extraction": extraction, "mapping": mapping, "drafting": drafting, "qa": qa}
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


# ---------------------------------------------------------------- mapping
_STOP = set("""the a an and or of to in on for by with within from at as is are be been shall must
all any each every such this that these those its their it which who whom may can not no than
other into upon under over per least once twice where when regulated entity entities res re
ensure including include case basis manner made make""".split())
_NUM_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
              "eight": 8, "nine": 9, "ten": 10, "twelve": 12}
_QTY = re.compile(r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten|twelve)[\s-]+"
                  r"(hours?|days?|months?|years?|percent)\b", re.I)
# how many times per year: "annually", "once a year", "once every financial year", "twice in a financial year"
_FREQ = re.compile(r"\b(?:at least\s+)?(annually|yearly|half-yearly|quarterly|monthly|"
                   r"(?:once|twice)(?:\s+(?:a|every|in a|per|each))?(?:\s+financial)?\s+year)\b", re.I)
_PER_YEAR = {"annually": 1, "yearly": 1, "half-yearly": 2, "quarterly": 4, "monthly": 12}
_RECIPIENT = re.compile(r"\b(?:to|with)\s+(?:the\s+)?(Reserve Bank|RBI|SEBI|IRDAI|Data Protection Board)\b", re.I)


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z][a-z-]{2,}", text.lower())
    return {w.rstrip("s") for w in words if w not in _STOP}


def _quantities(text: str) -> dict[str, int]:
    """{'hour': 6, 'year': 2, 'times': 2} - the specifics a policy must match."""
    found = {}
    for num, unit in _QTY.findall(text):
        n = int(num) if num.isdigit() else _NUM_WORDS[num.lower()]
        found.setdefault(unit.lower().rstrip("s"), n)
    for phrase in _FREQ.findall(text):
        p = phrase.lower()
        found.setdefault("per_year", _PER_YEAR.get(p, 2 if p.startswith("twice") else 1))
    return found


def _say(unit: str, n: int) -> str:
    """Readable quantity: (per_year, 2) -> 'twice a year', (day, 180) -> '180 days', (percent, 10) -> '10 percent'."""
    if unit == "per_year":
        return {1: "once a year", 2: "twice a year"}.get(n, f"{n} times a year")
    if unit == "percent":
        return f"{n} percent"
    return f"{n} {unit}{'' if n == 1 else 's'}"


def _score(a: set[str], b: set[str]) -> float:
    return len(a & b) / ((len(a) * len(b)) ** 0.5) if a and b else 0.0


def mapping(obligations: list[dict], policies: list[dict], controls: list[dict]) -> dict:
    findings = []
    for o in obligations:
        text = f"{o['requirement']} {o['quote']}"
        toks = _tokens(text)
        best_p = max(policies, key=lambda p: _score(toks, _tokens(f"{p['title']} {p['section_title']} {p['text']}")),
                     default=None)
        p_score = _score(toks, _tokens(f"{best_p['title']} {best_p['section_title']} {best_p['text']}")) if best_p else 0
        if p_score < 0.15:
            best_p = None

        def c_score(c):
            s = _score(toks, _tokens(f"{c['name']} {c['description']}"))
            return s + (0.1 if best_p and c["policy_code"] == best_p["code"] else 0)
        best_c = max(controls, key=c_score, default=None)
        if best_c and c_score(best_c) < 0.2:
            best_c = None

        need = _quantities(o["quote"])
        matched_text = " ".join([best_p["text"] if best_p else "", best_c["description"] if best_c else ""])
        have = _quantities(matched_text)
        recipient = _RECIPIENT.search(o["quote"]) if is_reporting_obligation(o["quote"]) else None
        if not best_p and not best_c:
            coverage, why = "gap", "No approved policy or control addresses this obligation."
        elif recipient and recipient.group(1).lower() not in matched_text.lower():
            coverage = "gap"
            why = (f"The circular requires reporting to the {recipient.group(1)}; the matched policy and "
                   f"control only provide for internal reporting.")
        elif need and all(have.get(u) == n for u, n in need.items()):
            coverage, why = "covered", "The matched policy states the same requirement."
        elif any(u in have and have[u] != n for u, n in need.items()):
            diffs = ", ".join(f"the circular requires {_say(u, n)} but the policy states {_say(u, have[u])}"
                              for u, n in need.items() if u in have and have[u] != n)
            coverage, why = "gap", f"Conflicting requirement: {diffs}."
        else:
            coverage, why = "partial", "Related policy exists but does not explicitly meet this requirement."

        ref = best_p["ref"] if best_p else None
        findings.append({
            "obligation_code": o["code"],
            "policy_refs": [ref] if ref else [],
            "control_codes": [best_c["code"]] if best_c else [],
            "coverage": coverage,
            "severity": {"gap": "high", "partial": "medium", "covered": "low"}[coverage],
            "rationale": (f"Closest match: {ref} ({best_p['section_title']}). " if best_p else "") + why,
            "confidence": 0.7 if coverage != "partial" else 0.6,
        })
    return {"findings": findings}


# ---------------------------------------------------------------- drafting
def _apply_quantities(policy_text: str, need: dict[str, int]) -> str:
    """Rewrite e.g. '90 days' -> '180 days' where the regulation sets a different value."""
    def repl(m):
        unit = m.group(2).lower().rstrip("s")
        if unit in need:
            n = need[unit]
            return f"{n} {unit}{'s' if n != 1 else ''}"
        return m.group(0)
    text = _QTY.sub(repl, policy_text)
    if "per_year" in need:
        n = need["per_year"]
        text = _FREQ.sub({1: "at least once a year", 2: "at least twice a year"}.get(n, f"{n} times a year"), text)
    return text


def drafting(findings: list[dict]) -> dict:
    actions = []
    for f in findings:
        pol = f["policies"][0] if f["policies"] else None
        ctrl = f["controls"][0] if f["controls"] else None
        owner = (ctrl or {}).get("owner") or (pol or {}).get("owner") or ""
        src = f"{f['regulator']} clause {f['clause_ref']}"
        if pol:
            proposed = _apply_quantities(pol["text"], _quantities(f["quote"]))
            if proposed == pol["text"]:
                proposed = f"{pol['text']} In line with {src}: {f['requirement']}"
            title = f"Update {pol['ref']} to meet {src}"
        else:
            proposed, title = "", f"Implement {src}: {f['requirement'][:60]}"
        actions.append({
            "finding_code": f["code"],
            "title": title,
            "description": f"{f['requirement']} Required by {src}. {f['rationale']} "
                           f"Done when the policy is updated, the control is in place and evidence is retained.",
            "owner_name": owner,
            "policy_ref": pol["ref"] if pol else "",
            "policy_proposed_text": proposed,
            "due_date": f["due_date"],
        })
    return {"actions": actions}


# ---------------------------------------------------------------- policy Q&A
_SYNONYMS = {"sheet": "spreadsheet", "excel": "spreadsheet", "gsheet": "spreadsheet", "drive": "drive",
             "chatgpt": "generative", "gpt": "generative", "app": "application", "saas": "saas",
             "keep": "store", "save": "store", "upload": "store", "store": "store", "stored": "store",
             "storing": "store", "kept": "store", "saved": "store", "breach": "breach",
             "leak": "breach", "vendor": "vendor", "supplier": "vendor", "share": "access"}
_PROHIBIT = re.compile(r"\b(prohibited|must not|may only|not permitted|shall not)\b", re.I)
_YES_NO_Q = re.compile(r"^\s*(can|may|could|is it (ok|okay|allowed)|are we allowed|am i allowed|should)\b", re.I)
_POLICY_CODE = re.compile(r"\b([A-Z]+-POL-\d+)\b")


def _q_tokens(text: str) -> set[str]:
    return {_SYNONYMS.get(t, t) for t in _tokens(text)}


def qa(question: str, policies: list[dict]) -> dict:
    q = _q_tokens(question)
    def score(p):  # share of the question's words the section covers (+ small similarity tie-break)
        t = _q_tokens(f"{p['title']} {p['section_title']} {p['text']}")
        return (len(q & t) / len(q) if q else 0) * 0.5 + _score(q, t) * 0.5
    ranked = sorted(policies, key=score, reverse=True)
    if not ranked or score(ranked[0]) < 0.12:
        return {"answer": "", "answer_type": "not_covered", "citations": [], "confidence": 0.0}

    best = ranked[0]
    cited = [best]
    for code in _POLICY_CODE.findall(best["text"]):          # follow "...approved under TPR-POL-04"
        refs = [p for p in ranked if p["ref"].startswith(code + " ")]
        if refs and refs[0] not in cited:
            cited.append(refs[0])

    sentences = [s for s in re.split(r"(?<=[.])\s+", best["text"]) if s]
    relevant = sorted(sentences, key=lambda s: _score(q, _q_tokens(s)), reverse=True)[:2]
    prohibition = next((s for s in sentences if _PROHIBIT.search(s)), None)
    if prohibition and prohibition not in relevant:   # a prohibition always matters for "can we...?"
        relevant.append(prohibition)
    relevant.sort(key=sentences.index)
    if _YES_NO_Q.search(question):
        verdict, kind = ("No.", "no") if prohibition else ("It depends.", "depends")
    else:
        verdict, kind = "", "info"
    answer = f"{verdict} {' '.join(relevant)} ({', '.join(p['ref'] for p in cited)})".strip()
    return {"answer": answer, "answer_type": kind, "citations": [p["ref"] for p in cited],
            "confidence": 0.7}
