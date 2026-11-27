"""Passwords and JWT access tokens.

- Passwords are stored as PBKDF2-SHA256 hashes with a random salt (Python standard library),
  in the form  pbkdf2_sha256$<iterations>$<salt hex>$<hash hex>.
- A login returns a signed JWT (HS256) holding the user id and role, valid for
  JWT_EXPIRE_MINUTES. The API re-checks the user on every request, so deactivating a user
  or changing their role takes effect immediately.
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt

from ..config import get_settings
from ..models import User

ALGORITHM = "HS256"
_SCHEME = "pbkdf2_sha256"


def hash_password(password: str) -> str:
    iterations = get_settings().password_hash_iterations
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return f"{_SCHEME}${iterations}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iterations, salt, expected = stored.split("$")
        if scheme != _SCHEME:
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations))
    except (ValueError, TypeError):
        return False          # empty or malformed hash -> the account cannot log in
    return hmac.compare_digest(digest.hex(), expected)


def create_access_token(user: User) -> tuple[str, datetime]:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expires = now + timedelta(minutes=settings.jwt_expire_minutes)
    payload = {"sub": str(user.id), "role": user.role.value, "iat": now, "exp": expires}
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM), expires


def decode_access_token(token: str) -> dict:
    """Raises jwt.PyJWTError (expired, bad signature, malformed)."""
    return jwt.decode(token, get_settings().jwt_secret, algorithms=[ALGORITHM],
                      options={"require": ["sub", "exp"]})
