"""Phase 5 gate: mapping + gap analysis + drafting + background pipeline.

AI output is never trusted blindly: references are validated, the severity rubric is enforced,
owners must exist, every obligation gets a finding, and nothing skips officer review."""
from datetime import date, timedelta

import pytest

from backend.app import models as m
from backend.app.agents import drafting, mapping, pipeline
from backend.app.agents.drafting import DraftedAction, DraftingResult
from backend.app.agents.mapping import MappedFinding, MappingResult
from backend.app.config import get_settings
from backend.app.llm.client import LLMError
from backend.app.models import Coverage, Severity
from backend.app.services.severity import apply_rubric

CIRCULARS = get_settings().data_dir / "circulars"
TODAY = date(2026, 11, 27)


# ---------------------------------------------------------------- severity rubric
@pytest.mark.parametrize("coverage,ai,due,text,expected", [
    (Coverage.covered, Severity.critical, None, "x", Severity.low),
    (Coverage.partial, Severity.low, None, "x", Severity.medium),
    (Coverage.partial, Severity.critical, None, "x", Severity.high),           # capped
    (Coverage.gap, Severity.low, None, "maintain logs", Severity.high),        # floor
    (Coverage.gap, Severity.critical, None, "maintain logs", Severity.critical),  # AI may go higher
    (Coverage.gap, Severity.high, TODAY + timedelta(days=10), "maintain logs", Severity.critical),
    (Coverage.gap, Severity.high, TODAY - timedelta(days=5), "maintain logs", Severity.critical),
    (Coverage.gap, Severity.high, TODAY + timedelta(days=90), "maintain logs", Severity.high),
    (Coverage.gap, Severity.high, None, "report all incidents to the Reserve Bank", Severity.critical),
    (Coverage.gap, Severity.high, None, "give intimation to the Data Protection Board", Severity.critical),
])
def test_severity_rubric(coverage, ai, due, text, expected):
    final, note = apply_rubric(coverage, ai, due, text, TODAY)
    assert final == expected
    assert (note == "") == (final == ai)


# ---------------------------------------------------------------- helpers
def _seed_and_upload(client, name="02_rbi_cyber_incident_reporting.pdf") -> int:
    assert client.post("/seed").status_code == 200
    with open(CIRCULARS / name, "rb") as f:
        r = client.post("/documents/upload", files={"file": (name, f, "application/pdf")})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _extracted_doc(client, db, name="02_rbi_cyber_incident_reporting.pdf") -> m.Document:
    """Upload + run only extraction (so mapping/drafting can be tested with fake AI output)."""
    from backend.app.agents import extraction
    doc = db.get(m.Document, _seed_and_upload(client, name))
    extraction.store_obligations(db, doc, extraction.extract(doc))
    db.commit()
    return doc


def _obligation(db, doc, clause_ref) -> m.Obligation:
    return db.query(m.Obligation).filter_by(document_id=doc.id, clause_ref=clause_ref).first()


# ---------------------------------------------------------------- mapping validation
def test_mapping_validates_ai_references_and_fills_missing(client, db):
    doc = _extracted_doc(client, db)
    ob21, ob31, ob41 = (_obligation(db, doc, r) for r in ("2.1", "3.1", "4.1"))
    fake = MappingResult(findings=[
        MappedFinding(obligation_code=ob21.code, policy_refs=["IS-POL-07 §5.2", "XX-POL-99 §1.1"],
                      control_codes=["CTRL-IT-014", "CTRL-FAKE-1"], coverage=Coverage.partial,
                      severity=Severity.low, rationale="24h internal vs 6h RBI", confidence=0.95),
        MappedFinding(obligation_code=ob31.code, policy_refs=["AI-POL-06 §1.1"],   # draft policy!
                      control_codes=[], coverage=Coverage.covered, severity=Severity.low,
                      rationale="claims covered", confidence=0.9),
        MappedFinding(obligation_code=ob41.code, policy_refs=["IS-POL-07 §6.1"], control_codes=["CTRL-IT-040"],
                      coverage=Coverage.covered, severity=Severity.high, rationale="ok", confidence=0.9),
    ])
    counts = mapping.store_findings(db, doc, fake, TODAY)
    db.commit()
    obligations = db.query(m.Obligation).filter_by(document_id=doc.id).all()
    assert sum(counts.values()) == len(obligations)                 # one finding per obligation, always

    f21 = ob21.finding
    assert f21.severity == Severity.medium and f21.review_status == m.ReviewStatus.pending_review
    assert {l.target_type for l in f21.links} == {m.LinkTarget.policy, m.LinkTarget.control}
    assert len(f21.links) == 2                                       # fake refs dropped
    assert f21.confidence <= ob21.confidence                          # never more sure than the obligation
    assert f21.original_ai_output["severity"] == "low"                # AI's version kept for audit
    note = db.query(m.AuditLog).filter_by(entity_code=f21.code, action="mapped").one().comment
    assert "XX-POL-99" in note and "CTRL-FAKE-1" in note and "Severity changed from low to medium" in note

    f31 = ob31.finding                                                # draft policy can't give coverage
    assert f31.coverage == Coverage.gap and f31.links == []
    assert ob41.finding.coverage == Coverage.covered and ob41.finding.severity == Severity.low

    missing = [o for o in obligations if o.id not in (ob21.id, ob31.id, ob41.id)]
    assert missing and all(o.finding.coverage == Coverage.gap and o.finding.confidence == 0.3 for o in missing)


# ---------------------------------------------------------------- drafting validation
def test_drafting_validates_owner_dates_and_redline(client, db):
    doc = _extracted_doc(client, db)
    mapping.store_findings(db, doc, mapping.map_obligations(db, doc, TODAY), TODAY)
    db.commit()
    f = _obligation(db, doc, "3.1").finding                       # log retention gap
    other = [x for x in drafting._open_findings(db, doc) if x.id != f.id][0]
    fake = DraftingResult(actions=[
        DraftedAction(finding_code=f.code, title="Extend log retention", description="d",
                      owner_name="Someone Unknown", policy_ref="IS-POL-01 §3.4",
                      policy_proposed_text="Logs shall be retained for 180 days in India.",
                      due_date="2030-01-01"),
        DraftedAction(finding_code=other.code, title="t", description="d", owner_name="Meera Shah",
                      policy_ref="IS-POL-07 §5.2",
                      policy_proposed_text=db.query(m.Policy).filter_by(code="IS-POL-07", section_ref="5.2").one().text,
                      due_date=""),
    ])
    drafting.store_actions(db, doc, fake, TODAY)
    db.commit()
    db.refresh(f)
    a = f.actions[0]
    assert a.status == m.ActionStatus.draft
    assert a.owner.name == "Rahul Verma"                           # unknown owner -> control owner
    assert a.due_date == f.obligation.due_date                     # clamped to the regulatory deadline
    assert "90 days" in a.policy_current_text                      # current text from DB, not AI
    assert a.policy_proposed_text.startswith("Logs shall be retained for 180 days")
    db.refresh(other)
    b = other.actions[0]
    assert b.owner.name == "Meera Shah" and b.policy_proposed_text == ""   # identical text -> no redline
    covered = [o.finding for o in db.query(m.Obligation).filter_by(document_id=doc.id)
               if o.finding.coverage == Coverage.covered]
    assert all(not x.actions for x in covered)                      # nothing to do when covered


# ---------------------------------------------------------------- full pipeline via API
def test_analyze_endpoint_runs_full_pipeline(client, db):
    doc_id = _seed_and_upload(client)
    r = client.post(f"/documents/{doc_id}/analyze")
    assert r.status_code == 202, r.text

    steps = {s["step"]: s for s in client.get(f"/documents/{doc_id}/pipeline").json()}
    assert all(s["status"] == "done" for s in steps.values()), steps
    assert steps["extraction"]["message"].startswith("Extracted ")
    assert steps["citation_check"]["message"].endswith("citations verified")
    assert "gap" in steps["mapping"]["message"] and "Review Queue" in steps["drafting"]["message"]

    d = client.get(f"/documents/{doc_id}").json()
    assert d["status"] == "analysed" and d["summary"]
    assert d["obligation_count"] == d["pending_review_count"] > 0
    by_ref = {o["clause_ref"]: o for o in d["obligations"]}
    assert all(o["finding"]["review_status"] == "pending_review" for o in d["obligations"])
    assert by_ref["2.1"]["finding"]["coverage"] == "gap" and by_ref["2.1"]["finding"]["severity"] == "critical"
    assert by_ref["4.1"]["finding"]["coverage"] == "covered" and by_ref["4.1"]["finding"]["severity"] == "low"

    f21 = db.query(m.Finding).filter_by(code=by_ref["2.1"]["finding"]["code"]).one()
    targets = {(l.target_type, l.target_id) for l in f21.links}
    assert (m.LinkTarget.policy, db.query(m.Policy).filter_by(code="IS-POL-07", section_ref="5.2").one().id) in targets
    assert (m.LinkTarget.control, db.query(m.Control).filter_by(code="CTRL-IT-014").one().id) in targets
    assert all(a.status == m.ActionStatus.draft for a in db.query(m.ActionItem))

    log_action = db.query(m.Finding).filter_by(code=by_ref["3.1"]["finding"]["code"]).one().actions[0]
    assert "90 days" in log_action.policy_current_text and "180 days" in log_action.policy_proposed_text


def test_reanalysis_replaces_results_without_duplicates(client, db):
    doc_id = _seed_and_upload(client)
    client.post(f"/documents/{doc_id}/analyze")
    before = (db.query(m.Obligation).count(), db.query(m.Finding).count(), db.query(m.ActionItem).count())
    assert client.post(f"/documents/{doc_id}/analyze").status_code == 202
    db.expire_all()
    assert (db.query(m.Obligation).count(), db.query(m.Finding).count(), db.query(m.ActionItem).count()) == before


def test_reanalysis_blocked_after_officer_review(client, db):
    doc_id = _seed_and_upload(client)
    client.post(f"/documents/{doc_id}/analyze")
    f = db.query(m.Finding).first()
    f.review_status = m.ReviewStatus.approved
    db.commit()
    r = client.post(f"/documents/{doc_id}/analyze")
    assert r.status_code == 409 and "already been reviewed" in r.json()["detail"]


def test_analysis_already_running_is_blocked(client, db):
    doc_id = _seed_and_upload(client)
    doc = db.get(m.Document, doc_id)
    doc.status = m.DocumentStatus.analysing
    db.commit()
    assert client.post(f"/documents/{doc_id}/analyze").status_code == 409


def test_ai_failure_is_recorded_on_the_failing_step(client, db, monkeypatch):
    doc_id = _seed_and_upload(client)

    def boom(*a, **k):
        raise LLMError("Anthropic API rate limit reached - wait a minute and retry")
    monkeypatch.setattr(mapping, "map_obligations", boom)

    assert client.post(f"/documents/{doc_id}/analyze").status_code == 202
    steps = {s["step"]: s for s in client.get(f"/documents/{doc_id}/pipeline").json()}
    assert steps["extraction"]["status"] == steps["citation_check"]["status"] == "done"
    assert steps["mapping"]["status"] == "error" and "rate limit" in steps["mapping"]["message"]
    assert steps["drafting"]["status"] == "pending"
    db.expire_all()
    doc = db.get(m.Document, doc_id)
    assert doc.status == m.DocumentStatus.error
    assert db.query(m.AuditLog).filter_by(entity_code=doc.code, action="analysis_failed").count() == 1

    monkeypatch.undo()                                         # retry after the failure works
    assert client.post(f"/documents/{doc_id}/analyze").status_code == 202
    db.expire_all()
    assert db.get(m.Document, doc_id).status == m.DocumentStatus.analysed


def test_unexpected_errors_are_also_recorded(client, db, monkeypatch):
    doc_id = _seed_and_upload(client)
    monkeypatch.setattr(drafting, "draft_actions", lambda *a, **k: 1 / 0)
    client.post(f"/documents/{doc_id}/analyze")
    steps = {s["step"]: s for s in client.get(f"/documents/{doc_id}/pipeline").json()}
    assert steps["drafting"]["status"] == "error" and "ZeroDivisionError" in steps["drafting"]["message"]


def test_concurrent_analyses_do_not_collide(client, db, monkeypatch):
    """Regression: 4 circulars analysed at once used to generate duplicate ACT-/OBL- codes."""
    import threading
    import time
    client.post("/seed")
    ids = []
    for pdf in sorted(CIRCULARS.glob("*.pdf")):
        with open(pdf, "rb") as f:
            ids.append(client.post("/documents/upload", files={"file": (pdf.name, f, "application/pdf")}).json()["id"])
    for doc_id in ids:
        pipeline.prepare_analysis(db, db.get(m.Document, doc_id))

    real_draft = drafting.draft_actions
    def slow_draft(*a, **k):                       # widen the window in which runs overlap
        time.sleep(0.2)
        return real_draft(*a, **k)
    monkeypatch.setattr(drafting, "draft_actions", slow_draft)

    threads = [threading.Thread(target=pipeline.run_analysis, args=(i, TODAY)) for i in ids]
    [t.start() for t in threads]
    [t.join() for t in threads]

    db.expire_all()
    assert {db.get(m.Document, i).status for i in ids} == {m.DocumentStatus.analysed}
    for model in (m.Obligation, m.Finding, m.ActionItem):
        codes = [x.code for x in db.query(model)]
        assert codes and len(codes) == len(set(codes))


def test_interrupted_run_is_recovered_on_startup(client, db):
    doc_id = _seed_and_upload(client)
    doc = db.get(m.Document, doc_id)
    doc.status = m.DocumentStatus.analysing
    next(r for r in doc.pipeline_runs if r.step == m.PipelineStep.mapping).status = m.StepStatus.running
    db.commit()
    assert pipeline.recover_interrupted(db) == 1
    db.expire_all()
    doc = db.get(m.Document, doc_id)
    run = next(r for r in doc.pipeline_runs if r.step == m.PipelineStep.mapping)
    assert doc.status == m.DocumentStatus.error and run.status == m.StepStatus.error
    assert "server restart" in run.message
