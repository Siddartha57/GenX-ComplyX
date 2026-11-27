"""Login (JWT), role-based access on every endpoint, user management and the DB upgrade."""
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session

from backend.app import models as m
from backend.app.config import get_settings
from backend.app.db import add_login_columns
from backend.app.services.seed import ensure_demo_users
from tests.auth import auth_headers

NO_AUTH = {"Authorization": ""}


def _login(client, username, password, role):
    return client.post("/auth/login", json={"username": username, "password": password, "role": role},
                       headers=NO_AUTH)


# ---------------------------------------------------------------- login
@pytest.mark.parametrize("username,password,role", [
    ("priya", "Priya@123", "officer"), ("rahul", "Rahul@123", "owner"), ("karan", "Karan@123", "employee")])
def test_demo_accounts_can_log_in(client, username, password, role):
    r = _login(client, username, password, role)
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer" and body["user"]["username"] == username and body["user"]["role"] == role
    expires = datetime.fromisoformat(body["expires_at"])
    assert timedelta(hours=7, minutes=59) < expires - datetime.now(timezone.utc) <= timedelta(hours=8)
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200 and me.json()["username"] == username


def test_login_failures_are_explained(client):
    assert _login(client, "priya", "wrong", "officer").status_code == 401
    assert _login(client, "nobody", "Priya@123", "officer").json()["detail"] == "Incorrect username or password"
    r = _login(client, "rahul", "Rahul@123", "officer")           # right password, wrong slider position
    assert r.status_code == 403 and "Control Owner" in r.json()["detail"]
    assert _login(client, "  PRIYA ", "Priya@123", "officer").status_code == 200   # username is case-insensitive


def test_passwords_are_hashed(db):
    priya = db.query(m.User).filter_by(username="priya").one()
    assert "Priya@123" not in priya.password_hash and priya.password_hash.startswith("pbkdf2_sha256$")


def test_demo_accounts_listed_for_login_page(client):
    accounts = client.get("/auth/demo-accounts", headers=NO_AUTH).json()
    assert {a["username"]: a["role"] for a in accounts} == {
        "priya": "officer", "rahul": "owner", "anita": "owner", "suresh": "owner", "meera": "owner",
        "karan": "employee"}


# ---------------------------------------------------------------- tokens
def test_requests_without_a_valid_token_are_rejected(client):
    assert client.get("/dashboard", headers=NO_AUTH).status_code == 401
    assert client.get("/dashboard", headers={"Authorization": "Bearer not-a-token"}).status_code == 401
    expired = jwt.encode({"sub": "1", "role": "officer", "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
                         get_settings().jwt_secret, algorithm="HS256")
    r = client.get("/dashboard", headers={"Authorization": f"Bearer {expired}"})
    assert r.status_code == 401 and "expired" in r.json()["detail"]
    forged = jwt.encode({"sub": "1", "role": "officer", "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
                        "some-other-secret-that-is-long-enough-123", algorithm="HS256")
    assert client.get("/dashboard", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    assert client.get("/health", headers=NO_AUTH).status_code == 200      # health stays public


# ---------------------------------------------------------------- role-based access
EMPLOYEE_FORBIDDEN = [("get", "/dashboard"), ("get", "/documents"), ("get", "/findings"), ("get", "/actions"),
                      ("get", "/policies"), ("get", "/controls"), ("get", "/audit"), ("get", "/users"),
                      ("post", "/seed")]


@pytest.mark.parametrize("method,path", EMPLOYEE_FORBIDDEN)
def test_employee_only_gets_the_policy_assistant(client, method, path):
    r = getattr(client, method)(path, headers=auth_headers("karan"))
    assert r.status_code == 403 and "Not allowed for your role" in r.json()["detail"]


def test_employee_can_ask_and_escalate_as_themselves(client):
    client.post("/seed")
    karan = auth_headers("karan")
    assert client.post("/qa", json={"question": "Can we store customer data in Google Sheets?"},
                       headers=karan).status_code == 200
    assert client.post("/qa/escalate", json={"question": "What is the canteen menu?"}, headers=karan).status_code == 201
    entry = client.get("/audit", params={"action": "escalated"}).json()[0]
    assert entry["actor_name"] == "Karan Mehta"         # identity comes from the token


def test_owner_can_read_but_not_decide(client):
    client.post("/seed")
    pdf = get_settings().data_dir / "circulars" / "02_rbi_cyber_incident_reporting.pdf"
    rahul = auth_headers("rahul")
    with open(pdf, "rb") as f:
        assert client.post("/documents/upload", files={"file": (pdf.name, f, "application/pdf")},
                           headers=rahul).status_code == 403
        f.seek(0)
        doc = client.post("/documents/upload", files={"file": (pdf.name, f, "application/pdf")}).json()
    assert client.post(f"/documents/{doc['id']}/analyze", headers=rahul).status_code == 403
    assert client.post(f"/documents/{doc['id']}/analyze").status_code == 202
    assert client.post("/seed", headers=rahul).status_code == 403

    findings = client.get("/findings", headers=rahul).json()           # read access is fine
    assert findings
    r = client.post(f"/findings/{findings[0]['id']}/review", json={"decision": "approve"}, headers=rahul)
    assert r.status_code == 403
    for f in findings:
        client.post(f"/findings/{f['id']}/review", json={"decision": "approve"})

    users = {u["name"]: u["id"] for u in client.get("/users").json()}
    everyone = client.get("/actions").json()
    assert {a["owner"]["name"] for a in everyone} - {"Rahul Verma"}     # other owners have work too
    mine = client.get("/actions", params={"owner_id": users["Anita Rao"]}, headers=rahul).json()
    assert mine and all(a["owner"]["name"] == "Rahul Verma" for a in mine)   # owners only ever see their own


# ---------------------------------------------------------------- user management
def test_officer_creates_a_user_who_can_log_in(client):
    r = client.post("/users", json={"name": "Neha Kapoor", "username": "Neha.K", "password": "Secret#2026",
                                    "role": "owner", "department": "Treasury"})
    assert r.status_code == 201 and r.json()["username"] == "neha.k" and r.json()["is_active"]
    assert _login(client, "neha.k", "Secret#2026", "owner").status_code == 200
    assert client.post("/users", json={"name": "Someone Else", "username": "neha.k", "password": "Secret#2026",
                                       "role": "owner"}).status_code == 409
    assert client.post("/users", json={"name": "Neha Kapoor", "username": "neha2", "password": "Secret#2026",
                                       "role": "owner"}).status_code == 409
    assert client.post("/users", json={"name": "Short Pw", "username": "shortpw", "password": "abc",
                                       "role": "owner"}).status_code == 422
    log = client.get("/audit", params={"action": "user_created"}).json()[0]
    assert log["actor_name"] == "Priya Menon" and "Secret#2026" not in str(log)


def test_only_officers_manage_users(client):
    body = {"name": "Neha Kapoor", "username": "neha", "password": "Secret#2026", "role": "owner"}
    assert client.post("/users", json=body, headers=auth_headers("rahul")).status_code == 403
    assert client.patch("/users/2", json={"is_active": False}, headers=auth_headers("rahul")).status_code == 403


def test_deactivate_reset_password_and_change_role(client):
    users = {u["username"]: u["id"] for u in client.get("/users").json()}
    old_token = auth_headers("anita")
    assert client.get("/actions", headers=old_token).status_code == 200

    assert client.patch(f"/users/{users['anita']}", json={"is_active": False}).json()["is_active"] is False
    assert client.get("/actions", headers=old_token).status_code == 401           # takes effect immediately
    assert _login(client, "anita", "Anita@123", "owner").status_code == 403
    assert "anita" not in {u["username"] for u in client.get("/users").json()}   # hidden from owner pickers
    assert "anita" in {u["username"] for u in client.get("/users", params={"include_inactive": True}).json()}
    client.patch(f"/users/{users['anita']}", json={"is_active": True})

    client.patch(f"/users/{users['anita']}", json={"password": "NewPass#99"})
    assert _login(client, "anita", "Anita@123", "owner").status_code == 401
    assert _login(client, "anita", "NewPass#99", "owner").status_code == 200

    token = auth_headers("suresh")
    client.patch(f"/users/{users['suresh']}", json={"role": "employee"})
    assert client.get("/auth/me", headers=token).status_code == 401              # must log in again
    assert _login(client, "suresh", "Suresh@123", "employee").status_code == 200

    log = client.get("/audit", params={"action": "user_updated"}).json()
    assert all("NewPass#99" not in str(e) for e in log)
    assert client.patch(f"/users/{users['suresh']}", json={"role": "employee"}).status_code == 422   # no change


def test_officer_cannot_lock_themselves_out(client):
    priya = client.get("/auth/me").json()["id"]
    assert client.patch(f"/users/{priya}", json={"is_active": False}).status_code == 422
    assert client.patch(f"/users/{priya}", json={"role": "owner"}).status_code == 422


def test_inactive_users_cannot_be_assigned_actions(client):
    users = {u["username"]: u["id"] for u in client.get("/users").json()}
    client.patch(f"/users/{users['meera']}", json={"is_active": False})
    client.post("/seed")
    pdf = get_settings().data_dir / "circulars" / "02_rbi_cyber_incident_reporting.pdf"
    with open(pdf, "rb") as f:
        doc = client.post("/documents/upload", files={"file": (pdf.name, f, "application/pdf")}).json()
    client.post(f"/documents/{doc['id']}/analyze")
    f = client.get("/findings").json()[0]
    action = client.get(f"/findings/{f['id']}").json()["actions"][0]
    r = client.post(f"/findings/{f['id']}/review", json={"decision": "edit", "edits": {
        "actions": [{"id": action["id"], "owner_id": users["meera"]}]}})
    assert r.status_code == 422


# ---------------------------------------------------------------- database upgrade
def test_database_from_before_login_is_upgraded(tmp_path):
    """A complyx.db created before this feature has no login columns; startup adds them."""
    engine = create_engine(f"sqlite:///{(tmp_path / 'old.db').as_posix()}")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, name VARCHAR(120) UNIQUE, "
                          "role VARCHAR(8), department VARCHAR(120))"))
        conn.execute(text("INSERT INTO users (name, role, department) VALUES ('Priya Menon', 'officer', 'Compliance')"))
    add_login_columns(engine)
    add_login_columns(engine)                       # safe to run on every start
    assert {"username", "password_hash", "is_active"} <= {c["name"] for c in inspect(engine).get_columns("users")}

    with Session(engine) as s:
        ensure_demo_users(s)
        priya = s.query(m.User).filter_by(name="Priya Menon").one()
        assert priya.username == "priya" and priya.password_hash and priya.is_active
        assert s.query(m.User).count() == 6          # the other demo users were added
    engine.dispose()


# ---------------------------------------------------------------- profile: change own password
@pytest.mark.parametrize("username,old", [("karan", "Karan@123"), ("rahul", "Rahul@123"), ("priya", "Priya@123")])
def test_every_role_can_change_their_own_password(client, username, old):
    me = auth_headers(username)
    r = client.post("/auth/me/password", json={"current_password": "wrong", "new_password": "Another#2026"}, headers=me)
    assert r.status_code == 400 and "incorrect" in r.json()["detail"]
    r = client.post("/auth/me/password", json={"current_password": old, "new_password": old}, headers=me)
    assert r.status_code == 422
    assert client.post("/auth/me/password", json={"current_password": old, "new_password": "short"},
                       headers=me).status_code == 422
    assert client.post("/auth/me/password", json={"current_password": old, "new_password": "Another#2026"},
                       headers=me).status_code == 204
    role = {"karan": "employee", "rahul": "owner", "priya": "officer"}[username]
    assert _login(client, username, old, role).status_code == 401
    assert _login(client, username, "Another#2026", role).status_code == 200
    log = client.get("/audit", params={"action": "password_changed"}).json()
    assert log and "Another#2026" not in str(log)


def test_url_ingestion_was_removed(client):
    assert client.post("/documents/from-url", json={"url": "https://www.rbi.org.in/x"}).status_code in (404, 405)
