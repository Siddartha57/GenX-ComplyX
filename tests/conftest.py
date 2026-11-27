"""Test setup: isolated temp SQLite DB + forced mock LLM mode.
Env vars are set BEFORE the app is imported so settings/engine pick them up.
Every test starts with a fresh database holding only the demo accounts, and the shared
client is logged in as the compliance officer."""
import os
import shutil
import tempfile
from pathlib import Path

_tmp = Path(tempfile.mkdtemp(prefix="complyx-test-"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_tmp / 'test.db').as_posix()}"
os.environ["LLM_MODE"] = "mock"
os.environ["LLM_MODEL"] = "claude-opus-5-5"   # pin, so the host shell environment can't change test results
os.environ["LLM_EFFORT"] = "high"
os.environ["UPLOAD_DIR"] = str(_tmp / "uploads")
os.environ["JWT_SECRET"] = "test-secret-for-complyx-tests-only-0123456789"
os.environ["PASSWORD_HASH_ITERATIONS"] = "1000"      # fast hashing; production default is 310k
os.environ["SHOW_DEMO_ACCOUNTS"] = "true"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend.app.db import Base, SessionLocal, engine, init_db  # noqa: E402
from backend.app.main import app  # noqa: E402
from backend.app.services.seed import ensure_demo_users  # noqa: E402
from tests.auth import auth_headers  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:  # runs lifespan -> creates tables
        yield c


@pytest.fixture(autouse=True)
def fresh_database(client):
    """Drop + recreate all tables (DROP is allowed even though audit_log rows are immutable),
    re-create the demo accounts, and log the shared client in as the officer (Priya).
    Tests act as someone else by passing headers=auth_headers("rahul")."""
    Base.metadata.drop_all(bind=engine)
    init_db()
    s = SessionLocal()
    try:
        ensure_demo_users(s)
    finally:
        s.close()
    shutil.rmtree(_tmp / "uploads", ignore_errors=True)
    client.headers["Authorization"] = auth_headers("priya")["Authorization"]
    yield


@pytest.fixture
def db(client):
    s = SessionLocal()
    try:
        yield s
    finally:
        s.rollback()
        s.close()
