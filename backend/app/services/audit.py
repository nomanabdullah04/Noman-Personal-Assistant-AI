"""Audit logging helper for sensitive owner actions."""

from typing import Any

from sqlalchemy.orm import Session

from app.models.entities import AuditLog


def record_audit_log(
    db: Session,
    *,
    owner_id: str,
    action: str,
    target_type: str,
    target_id: str | int,
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    """Persist an immutable audit log entry for an owner action."""
    entry = AuditLog(
        owner_id=owner_id,
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        metadata_json=metadata,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
