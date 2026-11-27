"""Who is calling: read the JWT from `Authorization: Bearer <token>` and check the role.

    current_user  - any logged-in, active user
    staff         - compliance officers and control owners (the compliance workspace)
    officer_only  - compliance officers (ingest, analyse, review, users, reference data)

Employees can only use the policy assistant (/qa) and their own profile (/auth/me).
"""
from collections.abc import Callable

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User, UserRole
from ..services.auth import decode_access_token

_bearer = HTTPBearer(auto_error=False, description="Access token from POST /auth/login")

ROLE_LABEL = {UserRole.officer: "Compliance Officer", UserRole.owner: "Control Owner",
              UserRole.employee: "Employee"}


def _unauthorized(message: str) -> HTTPException:
    return HTTPException(status_code=401, detail=message, headers={"WWW-Authenticate": "Bearer"})


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
                 db: Session = Depends(get_db)) -> User:
    if creds is None:
        raise _unauthorized("Please log in")
    try:
        payload = decode_access_token(creds.credentials)
        user_id = int(payload["sub"])
    except jwt.ExpiredSignatureError:
        raise _unauthorized("Your session has expired - please log in again")
    except (jwt.PyJWTError, ValueError, KeyError):
        raise _unauthorized("Invalid session - please log in again")
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise _unauthorized("This account is no longer active")
    if payload.get("role") != user.role.value:
        raise _unauthorized("Your role has changed - please log in again")
    return user


def require_roles(*roles: UserRole) -> Callable[..., User]:
    allowed = " or ".join(ROLE_LABEL[r] for r in roles)

    def checker(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail=f"Not allowed for your role - this needs: {allowed}")
        return user

    return checker


staff = require_roles(UserRole.officer, UserRole.owner)
officer_only = require_roles(UserRole.officer)
