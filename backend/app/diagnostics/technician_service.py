"""Technician responses to pending requests.

A request is answered exactly once. The answer is validated per request kind, recorded,
and the orchestrator is scheduled to resume the waiting tool invocation.
"""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.orchestration.orchestrator import set_status
from app.api.services import AppServices
from app.authentication.models import User
from app.core.errors import ConflictError, NotFoundError, ValidationFailedError
from app.core.time import utcnow
from app.diagnostics.models import TechnicianRequest
from app.measurements.units import UnitError, normalise_manual_reading
from app.sessions.models import DiagnosticSession, ToolInvocation
from app.sessions.service import ensure_operator
from app.sessions.state_machine import SessionStatus
from app.sessions.timeline import SessionTimeline
from fwc_instruments import MeasurementFunction


class TechnicianResponse(BaseModel):
    action: Literal["confirm", "decline", "submit", "answer", "accept", "continue"]
    note: str | None = Field(default=None, max_length=1000)
    # manual_measurement
    value: float | None = None
    unit: str | None = Field(default=None, max_length=8)
    overload: bool = False
    continuity: bool | None = None
    # confirmation
    answer: bool | None = None
    # text_input
    text: str | None = Field(default=None, max_length=2000)
    # verification
    result: Literal["pass", "fail", "partial"] | None = None


_ALLOWED: dict[str, set[str]] = {
    "probe_placement": {"confirm", "decline"},
    "technician_action": {"confirm", "decline"},
    "manual_measurement": {"submit", "decline"},
    "confirmation": {"answer", "decline"},
    "text_input": {"submit", "decline"},
    "verification": {"submit", "decline"},
    "review_conclusion": {"accept", "continue"},
}


def _validate(request: TechnicianRequest, body: TechnicianResponse) -> dict[str, Any]:
    allowed = _ALLOWED.get(request.kind, set())
    if body.action not in allowed:
        raise ValidationFailedError(
            f"Action '{body.action}' is not valid for a {request.kind} request",
            details={"allowed": sorted(allowed)},
        )
    response: dict[str, Any] = {"action": body.action, "note": body.note}
    if body.action == "decline":
        return response
    if request.kind == "manual_measurement":
        fn = MeasurementFunction(request.details["function"])
        try:
            reading = normalise_manual_reading(
                fn, value=body.value, unit=body.unit, overload=body.overload,
                continuity=body.continuity,
            )
        except UnitError as exc:
            raise ValidationFailedError(str(exc), code="invalid_reading") from exc
        response["reading"] = {
            "value": reading.value, "unit": reading.unit, "display": reading.display,
            "overload": reading.overload, "continuity": reading.continuity,
            "entered": {"value": body.value, "unit": body.unit, "overload": body.overload},
        }
    elif request.kind == "confirmation":
        if body.answer is None:
            raise ValidationFailedError("An answer (yes/no) is required")
        response["answer"] = body.answer
    elif request.kind == "text_input":
        if not body.text or not body.text.strip():
            raise ValidationFailedError("Text is required")
        response["text"] = body.text.strip()
    elif request.kind == "verification":
        if body.result is None:
            raise ValidationFailedError("A verification result is required")
        response["result"] = body.result
    elif request.kind == "review_conclusion" and body.action == "continue" and not body.note:
        raise ValidationFailedError("Explain what should be investigated further")
    return response


async def respond(
    db: AsyncSession,
    services: AppServices,
    session: DiagnosticSession,
    request_id: uuid.UUID,
    body: TechnicianResponse,
    user: User,
) -> TechnicianRequest:
    ensure_operator(session, user)
    request = await db.get(TechnicianRequest, request_id, populate_existing=True)
    if request is None or request.session_id != session.id:
        raise NotFoundError("Technician request not found")
    if request.status != "pending":
        raise ConflictError("This request has already been answered", code="request_already_answered")
    waiting = {
        SessionStatus.WAITING_FOR_TECHNICIAN.value,
        SessionStatus.WAITING_FOR_MEASUREMENT.value,
        SessionStatus.REVIEWING_RESULTS.value,
    }
    if session.status not in waiting:
        raise ConflictError(
            f"The session is {session.status}; resume it before answering",
            code="session_not_waiting",
        )
    response = _validate(request, body)
    request.status = "declined" if body.action == "decline" else "completed"
    request.response = response
    request.responded_by = user.id
    request.responded_at = utcnow()
    if request.tool_invocation_id is not None:
        inv = await db.get(ToolInvocation, request.tool_invocation_id)
        if inv is not None and inv.status == "waiting_technician":
            inv.status = "awaiting_resume"
    timeline = SessionTimeline(db, services.bus)
    set_status(session, SessionStatus.EXECUTING_TOOL)
    verb = {"decline": "declined", "continue": "asked to continue"}.get(body.action, "completed")
    timeline.record(
        session, "technician.responded", f"Technician {verb}: {request.title}",
        actor="technician",
        payload={"request_id": str(request.id), "kind": request.kind, "action": body.action},
    )
    await db.commit()
    timeline.publish()
    services.runner.schedule(session.id)
    return request


def serialize_request(r: TechnicianRequest) -> dict[str, Any]:
    return {
        "id": str(r.id),
        "session_id": str(r.session_id),
        "tool_invocation_id": str(r.tool_invocation_id) if r.tool_invocation_id else None,
        "kind": r.kind,
        "title": r.title,
        "instruction": r.instruction,
        "details": r.details,
        "status": r.status,
        "response": r.response,
        "responded_at": r.responded_at.isoformat() if r.responded_at else None,
        "created_at": r.created_at.isoformat(),
    }
