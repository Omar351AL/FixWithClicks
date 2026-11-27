"""Recording session timeline events.

Usage: call :meth:`SessionTimeline.record` while the transaction is open, commit, then
call :meth:`SessionTimeline.publish` so live subscribers only ever see committed events.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.events.bus import EventBus
from app.sessions.models import DiagnosticSession, SessionEvent


def serialize_event(event: SessionEvent) -> dict[str, Any]:
    return {
        "id": str(event.id),
        "session_id": str(event.session_id),
        "sequence": event.sequence,
        "occurred_at": event.occurred_at.isoformat(),
        "event_type": event.event_type,
        "actor": event.actor,
        "summary": event.summary,
        "payload": event.payload,
    }


class SessionTimeline:
    def __init__(self, db: AsyncSession, bus: EventBus | None) -> None:
        self._db = db
        self._bus = bus
        self._pending: list[SessionEvent] = []

    def record(
        self,
        session: DiagnosticSession,
        event_type: str,
        summary: str,
        *,
        actor: str = "system",
        payload: dict[str, Any] | None = None,
    ) -> SessionEvent:
        session.event_sequence += 1
        event = SessionEvent(
            session_id=session.id,
            sequence=session.event_sequence,
            event_type=event_type,
            actor=actor,
            summary=summary[:2000],
            payload=payload or {},
        )
        self._db.add(event)
        self._pending.append(event)
        return event

    def publish(self) -> None:
        if self._bus is not None:
            for event in self._pending:
                self._bus.publish(event.session_id, {"type": "event", "event": serialize_event(event)})
        self._pending.clear()

    def discard(self) -> None:
        self._pending.clear()
