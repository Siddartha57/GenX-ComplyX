"""Phase 1 gate: API boots, schema is complete, integrity rules hold."""
import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError, StatementError

from backend.app import models as m
from backend.app.db import engine

EXPECTED_TABLES = {
    "users", "documents", "clauses", "pipeline_runs", "policies", "controls",
    "obligations", "findings", "finding_links", "action_items", "audit_log",
}


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["llm_mode"] == "mock"


def test_openapi_docs_available(client):
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_all_tables_created(client):
    assert EXPECTED_TABLES <= set(inspect(engine).get_table_names())


def test_invalid_enum_rejected(db):
    db.add(m.User(name="Bad Role", role="superuser"))
    with pytest.raises(StatementError):
        db.flush()


def _make_doc(db, code="DOC-T01"):
    doc = m.Document(code=code, title="Test circular", regulator="RBI",
                     source_type=m.SourceType.pdf, source="x.pdf")
    doc.clauses.append(m.Clause(clause_ref="1", text="Banks shall do X.", seq=1))
    db.add(doc)
    db.flush()
    return doc


def test_document_delete_cascades_to_clauses(db):
    doc = _make_doc(db)
    doc_id = doc.id
    db.delete(doc)
    db.flush()
    assert db.query(m.Clause).filter_by(document_id=doc_id).count() == 0


def test_unique_codes_enforced(db):
    _make_doc(db, "DOC-DUP")
    db.add(m.Document(code="DOC-DUP", title="t", regulator="RBI",
                      source_type=m.SourceType.pdf, source="y.pdf"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_audit_log_is_append_only(client):
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO audit_log (ts, actor_type, actor_name, action, entity_type, entity_code, comment) "
            "VALUES (CURRENT_TIMESTAMP, 'human', 'Tester', 'test', 'system', 'T-1', '')"))
    for stmt in ("UPDATE audit_log SET comment='tampered'", "DELETE FROM audit_log"):
        with pytest.raises(Exception, match="append-only"):
            with engine.begin() as conn:
                conn.execute(text(stmt))
