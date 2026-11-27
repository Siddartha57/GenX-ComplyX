"""Phase 6 gate: officer-in-the-loop review, owner workflow, dashboard, audit trail, Q&A."""
import csv
import io

import pytest

from backend.app import models as m
from tests.auth import auth_headers
from backend.app.config import get_settings

CIRCULARS = get_settings().data_dir / "circulars"


# ---------------------------------------------------------------- fixtures
@pytest.fixture
def analysed(client):
    """Seeded DB with the RBI cyber circular analysed. Returns helpers."""
    client.post("/seed")
    name = "02_rbi_cyber_incident_reporting.pdf"
    with open(CIRCULARS / name, "rb") as f:
        doc = client.post("/documents/upload", files={"file": (name, f, "application/pdf")}).json()
    assert client.post(f"/documents/{doc['id']}/analyze").status_code == 202
    users = {u["name"]: u["id"] for u in client.get("/users").json()}
    findings = client.get("/findings").json()
    by_clause = {f["clause_ref"]: f for f in findings}
    return {"doc": doc, "users": users, "findings": findings, "by_clause": by_clause}


def _review(client, finding_id, decision, reviewer_id, comment="", edits=None):
    """Review as the given user (by id) - the reviewer is whoever is logged in."""
    body = {"decision": decision, "comment": comment}
    if edits is not None:
        body["edits"] = edits
    return client.post(f"/findings/{finding_id}/review", json=body, headers=auth_headers(reviewer_id))


# ---------------------------------------------------------------- review queue
def test_queue_lists_pending_first_most_severe_first(client, analysed):
    items = analysed["findings"]
    assert len(items) == 5 and all(f["review_status"] == "pending_review" for f in items)
    ranks = [["critical", "high", "medium", "low"].index(f["severity"]) for f in items]
    assert ranks == sorted(ranks)
    assert client.get("/findings", params={"severity": "low"}).json()[0]["clause_ref"] == "4.1"
    assert len(client.get("/findings", params={"regulator": "SEBI"}).json()) == 0


def test_finding_detail_has_everything_the_review_panel_needs(client, analysed):
    f = analysed["by_clause"]["2.1"]
    d = client.get(f"/findings/{f['id']}").json()
    assert d["clause"]["text"].startswith("Reporting of incidents")
    assert d["obligation"]["quote"].lower() in d["clause"]["text"].lower()
    assert d["obligation"]["citation_verified"] is True
    assert [p["ref"] for p in d["policies"]] == ["IS-POL-07 §5.2"]
    assert d["controls"][0]["code"] == "CTRL-IT-014" and d["controls"][0]["owner"]["name"] == "Rahul Verma"
    a = d["actions"][0]
    assert a["status"] == "draft" and a["owner"]["name"] == "Rahul Verma" and a["policy_current_text"]
    assert d["rationale"] and d["original_ai_output"]["coverage"] == "gap" and d["reviewer"] is None
    assert client.get("/findings/99999").status_code == 404


# ---------------------------------------------------------------- decisions
def test_approve_opens_actions_and_is_audited(client, db, analysed):
    f, priya = analysed["by_clause"]["2.1"], analysed["users"]["Priya Menon"]
    r = _review(client, f["id"], "approve", priya, "Agree - regulator reporting gap")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["review_status"] == "approved" and d["reviewer"]["name"] == "Priya Menon" and d["reviewed_at"]
    assert all(a["status"] == "open" for a in d["actions"])

    entries = {(e["action"], e["entity_code"]) for e in client.get("/audit", params={"actor_type": "human"}).json()}
    assert ("approved", f["code"]) in entries
    assert ("assigned", d["actions"][0]["code"]) in entries

    assert _review(client, f["id"], "reject", priya, "changed my mind").status_code == 409  # decisions are final


def test_edit_and_approve_records_exact_before_after(client, analysed):
    f, priya, meera = analysed["by_clause"]["3.1"], analysed["users"]["Priya Menon"], analysed["users"]["Meera Shah"]
    action = client.get(f"/findings/{f['id']}").json()["actions"][0]
    edits = {"severity": "high", "rationale": "Logs are retained in-region already; only duration differs.",
             "actions": [{"id": action["id"], "owner_id": meera, "due_date": "2026-12-15",
                          "policy_proposed_text": "Logs shall be retained for 180 days in India."}]}
    r = _review(client, f["id"], "edit", priya, "Adjusted severity", edits)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["review_status"] == "edited" and d["severity"] == "high"
    a = d["actions"][0]
    assert a["owner"]["name"] == "Meera Shah" and a["due_date"] == "2026-12-15" and a["status"] == "open"
    assert d["original_ai_output"]["coverage"] == "gap"              # AI's own version is preserved

    log = client.get("/audit", params={"entity_code": f["code"], "action": "edited"}).json()[0]
    assert log["before"]["severity"] == "critical" and log["after"]["severity"] == "high"
    assert log["actor_type"] == "human" and log["actor_name"] == "Priya Menon"
    alog = client.get("/audit", params={"entity_code": action["code"], "action": "edited"}).json()[0]
    assert alog["before"]["owner_id"] == analysed["users"]["Rahul Verma"] and alog["after"]["owner_id"] == meera
    assert alog["after"]["policy_proposed_text"].startswith("Logs shall be retained")


def test_reject_requires_comment_and_cancels_actions(client, analysed):
    f, priya = analysed["by_clause"]["5"], analysed["users"]["Priya Menon"]
    r = _review(client, f["id"], "reject", priya, "   ")
    assert r.status_code == 422 and "comment is required" in r.json()["detail"]
    r = _review(client, f["id"], "reject", priya, "Generic timeline clause - covered by other findings")
    assert r.status_code == 200
    assert r.json()["review_status"] == "rejected" and all(a["status"] == "cancelled" for a in r.json()["actions"])


@pytest.mark.parametrize("who", ["Rahul Verma", "Karan Mehta"])
def test_only_officers_can_review(client, analysed, who):
    f = analysed["by_clause"]["2.2"]
    r = _review(client, f["id"], "approve", analysed["users"][who])
    assert r.status_code == 403
    assert client.get(f"/findings/{f['id']}").json()["review_status"] == "pending_review"


def test_invalid_edits_are_rejected_without_side_effects(client, analysed):
    f, priya = analysed["by_clause"]["2.2"], analysed["users"]["Priya Menon"]
    assert _review(client, f["id"], "edit", priya, edits={}).status_code == 422          # no changes
    other = analysed["by_clause"]["2.1"]
    foreign_action = client.get(f"/findings/{other['id']}").json()["actions"][0]["id"]
    r = _review(client, f["id"], "edit", priya, edits={"severity": "low", "actions": [{"id": foreign_action, "title": "x" * 5}]})
    assert r.status_code == 422
    r = _review(client, f["id"], "edit", priya, edits={"severity": "low", "actions": [
        {"id": client.get(f"/findings/{f['id']}").json()["actions"][0]["id"], "owner_id": analysed["users"]["Karan Mehta"]}]})
    assert r.status_code == 422 and "cannot own" in r.json()["detail"]
    d = client.get(f"/findings/{f['id']}").json()
    assert d["review_status"] == "pending_review" and d["severity"] == "critical"     # nothing was half-applied


# ---------------------------------------------------------------- owner workflow
def test_owner_workflow_and_permissions(client, analysed):
    users = analysed["users"]
    rahul, anita, priya = users["Rahul Verma"], users["Anita Rao"], users["Priya Menon"]
    f = analysed["by_clause"]["2.1"]
    action_id = client.get(f"/findings/{f['id']}").json()["actions"][0]["id"]

    # before approval, the owner can't see or move it
    assert all(a["id"] != action_id for a in client.get("/actions", params={"owner_id": rahul}).json())
    r = client.patch(f"/actions/{action_id}", json={"status": "in_progress"}, headers=auth_headers(rahul))
    assert r.status_code == 409 and "waiting for officer approval" in r.json()["detail"]

    _review(client, f["id"], "approve", priya)
    mine = client.get("/actions", params={"owner_id": rahul}).json()
    assert [a["id"] for a in mine] == [action_id] and mine[0]["severity"] == "critical"

    assert client.patch(f"/actions/{action_id}", json={"status": "in_progress"}, headers=auth_headers(anita)).status_code == 403
    r = client.patch(f"/actions/{action_id}", json={"status": "in_progress", "comment": "Started"}, headers=auth_headers(rahul))
    assert r.status_code == 200 and r.json()["status"] == "in_progress"
    assert client.patch(f"/actions/{action_id}", json={"status": "in_progress"}, headers=auth_headers(rahul)).status_code == 409
    assert client.patch(f"/actions/{action_id}", json={"status": "done"}, headers=auth_headers(priya)).json()["status"] == "done"

    log = client.get("/audit", params={"entity_code": mine[0]["code"], "action": "status_changed"}).json()
    assert [(e["before"]["status"], e["after"]["status"], e["actor_name"]) for e in log] == [
        ("in_progress", "done", "Priya Menon"), ("open", "in_progress", "Rahul Verma")]


# ---------------------------------------------------------------- dashboard
def test_dashboard_numbers_follow_decisions(client, analysed):
    d = client.get("/dashboard").json()
    assert d["pending_review"] == 5 and d["open_obligations"] == 4      # 4 gaps open, 1 covered
    assert d["critical_gaps"] == 4 and d["by_coverage"] == {"gap": 4, "covered": 1}
    assert d["by_regulator"] == {"RBI": 4} and d["recent_documents"][0]["code"] == analysed["doc"]["code"]
    assert d["upcoming_deadlines"][0]["status"] == "pending_review"

    priya = analysed["users"]["Priya Menon"]
    _review(client, analysed["by_clause"]["5"]["id"], "reject", priya, "duplicate")
    _review(client, analysed["by_clause"]["2.1"]["id"], "approve", priya)
    d = client.get("/dashboard").json()
    assert d["pending_review"] == 3 and d["open_obligations"] == 3
    assert d["actions_by_status"].get("open") == 1 and d["actions_by_status"].get("cancelled") == 1
    first = next(x for x in d["upcoming_deadlines"] if x["finding_code"] == analysed["by_clause"]["2.1"]["code"])
    assert first["status"] == "open" and first["owner"] == "Rahul Verma"


def test_overdue_actions_are_counted(client, db, analysed):
    priya = analysed["users"]["Priya Menon"]
    f = analysed["by_clause"]["2.2"]
    action = client.get(f"/findings/{f['id']}").json()["actions"][0]
    _review(client, f["id"], "edit", priya, edits={"actions": [{"id": action["id"], "due_date": "2026-01-01"}]})
    d = client.get("/dashboard").json()
    assert d["overdue_actions"] == 1
    assert client.get("/actions").json()[0]["is_overdue"] is True


# ---------------------------------------------------------------- audit trail
def test_audit_trail_tells_the_full_story_and_exports_csv(client, analysed):
    priya = analysed["users"]["Priya Menon"]
    _review(client, analysed["by_clause"]["2.1"]["id"], "approve", priya, "ok")
    trail = client.get("/audit", params={"limit": 2000}).json()
    actions = {e["action"] for e in trail}
    assert {"ingested", "extracted", "citations_checked", "mapped", "drafted", "approved", "assigned"} <= actions
    assert trail == sorted(trail, key=lambda e: e["id"], reverse=True)
    assert {e["actor_type"] for e in client.get("/audit", params={"actor_type": "ai"}).json()} == {"ai"}

    r = client.get("/audit/export.csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert rows[0][:5] == ["id", "timestamp_utc", "actor_type", "actor", "action"] and len(rows) == len(trail) + 1


# ---------------------------------------------------------------- traceability
def test_policy_traceability(client, analysed):
    t = client.get("/policies/IS-POL-07/traceability").json()
    s52 = next(s for s in t["sections"] if s["section_ref"] == "5.2")
    assert s52["findings"][0]["clause_ref"] == "2.1" and s52["findings"][0]["document"]["regulator"] == "RBI"
    assert client.get("/policies/NOPE-POL-1/traceability").status_code == 404
    assert next(p for p in client.get("/policies").json() if p["code"] == "IS-POL-07")["linked_findings"] >= 1


# ---------------------------------------------------------------- Q&A (grounded)
def test_qa_answers_from_approved_policies_with_citations(client):
    client.post("/seed")
    r = client.post("/qa", json={"question": "Can we store customer data in Google Sheets?"})
    assert r.status_code == 200, r.text
    a = r.json()
    assert a["answer_type"] == "no" and a["grounded"] is True
    refs = [c["ref"] for c in a["citations"]]
    assert refs[0] == "DP-POL-03 §4.1" and "TPR-POL-04 §2.3" in refs
    assert all(not ref.startswith("AI-POL-06") for ref in refs)              # draft policy never cited


def test_qa_says_not_covered_instead_of_guessing(client):
    client.post("/seed")
    a = client.post("/qa", json={"question": "What is the office canteen menu on Fridays?"}).json()
    assert a["answer_type"] == "not_covered" and a["grounded"] is False and a["citations"] == []
    assert "Compliance team" in a["answer"]
    r = client.post("/qa/escalate", json={"question": "What is the office canteen menu on Fridays?"})
    assert r.status_code == 201


def test_qa_drops_ungrounded_ai_answers(client, monkeypatch):
    """Even if the AI claims an answer, citing nothing valid (or only a draft policy) -> not covered."""
    client.post("/seed")
    from backend.app.llm import mock
    monkeypatch.setattr(mock, "qa", lambda **k: {"answer": "Yes, use any AI tool.", "answer_type": "yes",
                                                  "citations": ["AI-POL-06 §1.1", "FAKE-POL-9 §1"],
                                                  "confidence": 0.99})
    a = client.post("/qa", json={"question": "Can I paste customer data into ChatGPT?"}).json()
    assert a["answer_type"] == "not_covered" and a["grounded"] is False
