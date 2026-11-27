"""Single entry point for writing to the append-only audit trail."""
import json
from datetime import date, datetime
from enum import Enum
from typing import Any

from sqlalchemy.orm import Session

from ..models import ActorType, AuditLog


def _jsonable(value: Any) -> Any:
    """Make dates/enums JSON-safe so before/after snapshots always serialise."""
    def default(o):
        if isinstance(o, (date, datetime)):
            return o.isoformat()
        if isinstance(o, Enum):
            return o.value
        return str(o)
    return None if value is None else json.loads(json.dumps(value, default=default))


def log(
    db: Session,
    *,
    actor_type: ActorType,
    actor_name: str,
    action: str,
    entity_type: str,
    entity_code: str,
    before: dict | None = None,
    after: dict | None = None,
    comment: str = "",
) -> AuditLog:
    """Add an audit entry to the current transaction (committed with the change it describes)."""
    entry = AuditLog(
        actor_type=actor_type, actor_name=actor_name, action=action,
        entity_type=entity_type, entity_code=entity_code,
        before=_jsonable(before), after=_jsonable(after), comment=comment,
    )
    db.add(entry)
    return entry
