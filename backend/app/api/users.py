"""Users: list (officers and owners - for owner pickers), create and update (officers only)."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ActorType, User, UserRole
from ..schemas import UserCreateIn, UserOut, UserUpdateIn
from ..services import audit
from ..services.auth import hash_password
from .deps import officer_only, staff

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[UserOut])
def list_users(role: UserRole | None = None, include_inactive: bool = False,
               db: Session = Depends(get_db), _: User = Depends(staff)):
    q = select(User).order_by(User.id)
    if role:
        q = q.where(User.role == role)
    if not include_inactive:
        q = q.where(User.is_active.is_(True))
    return db.scalars(q).all()


@router.post("", response_model=UserOut, status_code=201,
             responses={409: {"description": "Username or name already in use"}})
def create_user(body: UserCreateIn, db: Session = Depends(get_db), officer: User = Depends(officer_only)):
    username = body.username.strip().lower()
    name = body.name.strip()
    if db.scalar(select(User).where(func.lower(User.username) == username)):
        raise HTTPException(status_code=409, detail=f"Username \"{username}\" is already taken")
    if db.scalar(select(User).where(User.name == name)):
        raise HTTPException(status_code=409, detail=f"A user called \"{name}\" already exists")
    user = User(name=name, username=username, role=body.role, department=body.department.strip(),
                password_hash=hash_password(body.password))
    db.add(user)
    db.flush()
    audit.log(db, actor_type=ActorType.human, actor_name=officer.name, action="user_created",
              entity_type="user", entity_code=username,
              after={"name": name, "role": body.role, "department": user.department})
    db.commit()
    return user


@router.patch("/{user_id}", response_model=UserOut,
              responses={404: {"description": "User not found"},
                         422: {"description": "No changes, or an officer locking themselves out"}})
def update_user(user_id: int, body: UserUpdateIn, db: Session = Depends(get_db),
                officer: User = Depends(officer_only)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if user.id == officer.id and (body.is_active is False or (body.role and body.role != UserRole.officer)):
        raise HTTPException(status_code=422,
                            detail="You cannot deactivate your own account or remove your own officer role")

    before, after = {}, {}
    for field in ("role", "department", "is_active"):
        value = getattr(body, field)
        if isinstance(value, str):
            value = value.strip()
        if value is not None and getattr(user, field) != value:
            before[field], after[field] = getattr(user, field), value
            setattr(user, field, value)
    if body.password:
        user.password_hash = hash_password(body.password)
        before["password"], after["password"] = "(hidden)", "reset"     # never log the password itself
    if not after:
        raise HTTPException(status_code=422, detail="No changes were made")
    audit.log(db, actor_type=ActorType.human, actor_name=officer.name, action="user_updated",
              entity_type="user", entity_code=user.username or user.name, before=before, after=after)
    db.commit()
    return user
