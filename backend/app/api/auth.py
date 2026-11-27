"""Login with username + password + the role chosen on the login page; returns a JWT."""
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import ActorType, User
from ..schemas import DemoAccount, LoginIn, PasswordChangeIn, TokenOut, UserOut
from ..services import audit
from ..services.auth import create_access_token, hash_password, verify_password
from ..services.seed import USERS
from .deps import ROLE_LABEL, current_user

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenOut,
             responses={401: {"description": "Wrong username or password"},
                        403: {"description": "Account is not of the selected role, or deactivated"}})
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(func.lower(User.username) == body.username.strip().lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Incorrect username or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="This account has been deactivated - contact a compliance officer")
    if user.role != body.role:
        actual = ROLE_LABEL[user.role]
        article = "an" if actual[0] in "AEIOU" else "a"
        raise HTTPException(status_code=403, detail=(
            f"This is {article} {actual} account - select \"{actual}\" on the slider"))
    token, expires = create_access_token(user)
    return TokenOut(access_token=token, expires_at=expires, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user


@router.post("/me/password", status_code=204, response_class=Response,
             responses={400: {"description": "Current password is wrong"},
                        422: {"description": "New password too short or same as the current one"}})
def change_my_password(body: PasswordChangeIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Any logged-in user can change their own password (from the Profile page)."""
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Your current password is incorrect")
    if body.new_password == body.current_password:
        raise HTTPException(status_code=422, detail="The new password must be different from the current one")
    user.password_hash = hash_password(body.new_password)
    audit.log(db, actor_type=ActorType.human, actor_name=user.name, action="password_changed",
              entity_type="user", entity_code=user.username or user.name)       # never log the password
    db.commit()
    return Response(status_code=204)


@router.get("/demo-accounts", response_model=list[DemoAccount])
def demo_accounts():
    """Demo usernames/passwords shown on the login page (empty when SHOW_DEMO_ACCOUNTS=false).
    These are the starting passwords; an officer may have changed them since."""
    if not get_settings().show_demo_accounts:
        return []
    return [DemoAccount(name=n, role=r, department=d, username=u, password=p) for n, r, d, u, p in USERS]
