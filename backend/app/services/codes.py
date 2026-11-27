"""Human-readable codes: DOC-001, OBL-007, F-012, ACT-004.

Codes are "max existing + 1", so two threads creating records at the same time could pick
the same code. Every write that generates codes must therefore hold `write_lock` until it
commits. Only short DB writes take the lock; slow AI calls run outside it, in parallel.
(The app runs as a single uvicorn process, so a process-wide lock is sufficient.)
"""
import threading

from sqlalchemy import select
from sqlalchemy.orm import Session

write_lock = threading.RLock()


def next_code(db: Session, model, prefix: str, width: int = 3) -> str:
    """Next free code for `model` (which must have a `code` column), e.g. next_code(db, Document, "DOC")."""
    codes = db.scalars(select(model.code).where(model.code.like(f"{prefix}-%"))).all()
    nums = [int(c.split("-")[-1]) for c in codes if c.split("-")[-1].isdigit()]
    return f"{prefix}-{(max(nums, default=0) + 1):0{width}d}"
