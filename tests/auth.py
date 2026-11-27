"""Test helper: an Authorization header for any user (imported after conftest set up the env)."""
from sqlalchemy import select

from backend.app.db import SessionLocal
from backend.app.models import User
from backend.app.services.auth import create_access_token


def auth_headers(user: str | int) -> dict[str, str]:
    """Authorization header for a user, by username ("rahul") or id."""
    s = SessionLocal()
    try:
        u = s.get(User, user) if isinstance(user, int) else s.scalar(select(User).where(User.username == user))
        assert u is not None, f"no such user {user!r}"
        token, _ = create_access_token(u)
    finally:
        s.close()
    return {"Authorization": f"Bearer {token}"}
