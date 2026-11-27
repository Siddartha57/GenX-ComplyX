"""Human-readable codes: DOC-001, OBL-007, F-012, ACT-004."""
from sqlalchemy import select
from sqlalchemy.orm import Session


def next_code(db: Session, model, prefix: str, width: int = 3) -> str:
    """Next free code for `model` (which must have a `code` column), e.g. next_code(db, Document, "DOC")."""
    codes = db.scalars(select(model.code).where(model.code.like(f"{prefix}-%"))).all()
    nums = [int(c.split("-")[-1]) for c in codes if c.split("-")[-1].isdigit()]
    return f"{prefix}-{(max(nums, default=0) + 1):0{width}d}"
