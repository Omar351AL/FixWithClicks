"""Audit trail helpers. Never put secrets in ``details``."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import AuditEvent
from app.authentication.models import User
from app.core.logging import redact_structure


def record_audit(
    db: AsyncSession,
    *,
    action: str,
    outcome: str = "success",
    actor: User | None = None,
    actor_username: str | None = None,
    target_type: str | None = None,
    target_id: str | None = None,
    ip_address: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditEvent:
    event = AuditEvent(
        actor_user_id=actor.id if actor else None,
        actor_username=actor.username if actor else actor_username,
        action=action,
        outcome=outcome,
        target_type=target_type,
        target_id=target_id,
        ip_address=ip_address,
        details=redact_structure(details or {}),
    )
    db.add(event)
    return event


def serialize_audit(e: AuditEvent) -> dict[str, Any]:
    return {
        "id": str(e.id),
        "occurred_at": e.occurred_at.isoformat(),
        "actor_user_id": str(e.actor_user_id) if e.actor_user_id else None,
        "actor_username": e.actor_username,
        "action": e.action,
        "outcome": e.outcome,
        "target_type": e.target_type,
        "target_id": e.target_id,
        "ip_address": e.ip_address,
        "details": e.details,
    }
