"""Append-only audit trail writer. Details hold ids, codes and hashes — never secrets or full content."""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import AuditEvent


def _plain(v):
    return v if v is None or isinstance(v, (int, float, bool, list, dict, str)) else str(v)


def audit(db: Session, actor: str, action: str, entity: str, entity_id: int | None, **details) -> None:
    db.add(AuditEvent(actor=actor, action=action, entity=entity, entity_id=entity_id, details={k: _plain(v) for k, v in details.items()}))
