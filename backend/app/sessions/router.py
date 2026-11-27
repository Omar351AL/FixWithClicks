"""Diagnostic session API."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.exc import StaleDataError

from app.api.services import AppServices, get_db, get_services
from app.authentication.dependencies import require_permission
from app.authentication.models import User
from app.authorization.roles import Permission, has_permission
from app.core.errors import ConflictError, NotFoundError
from app.core.time import utcnow
from app.diagnostics.models import Diagnosis, Hypothesis, Observation, RepairRecommendation, TechnicianRequest
from app.diagnostics.technician_service import TechnicianResponse, respond, serialize_request
from app.measurements.models import Measurement
from app.measurements.service import list_measurements, serialize_measurement
from app.reports.builder import generate_report, render_markdown
from app.reports.models import DiagnosticReport
from app.sessions import service
from app.sessions.models import DiagnosticSession, SessionEvent, ToolInvocation
from app.sessions.state_machine import TERMINAL, SessionStatus
from app.sessions.timeline import serialize_event

router = APIRouter(prefix="/sessions", tags=["sessions"])
_operator = require_permission(Permission.OPERATE_SESSIONS)


def _iso(value: Any) -> str | None:
    return value.isoformat() if value is not None else None


def serialize_session(s: DiagnosticSession) -> dict[str, Any]:
    return {
        "id": str(s.id),
        "owner_id": str(s.owner_id),
        "title": s.title,
        "device_name": s.device_name,
        "board_identifier": s.board_identifier,
        "device_description": s.device_description,
        "reported_symptoms": s.reported_symptoms,
        "status": s.status,
        "status_reason": s.status_reason,
        "stage": s.stage,
        "outcome": s.outcome,
        "instrument_mode": s.instrument_mode,
        "instrument_id": s.instrument_id,
        "is_simulated": s.instrument_mode == "simulated",
        "simulator_scenario_id": s.simulator_scenario_id,
        "power_state": s.power_state,
        "board_state": s.board_state,
        "model_configuration_id": str(s.model_configuration_id) if s.model_configuration_id else None,
        "provider": s.provider,
        "model_identifier": s.model_identifier,
        "model_display_name": s.model_display_name,
        "prompt_version": s.prompt_version,
        "instruction_language": s.instruction_language,
        "model_turns": s.model_turns,
        "tool_calls_count": s.tool_calls_count,
        "input_tokens": s.input_tokens,
        "output_tokens": s.output_tokens,
        "measurement_count": s.measurement_sequence,
        "last_error": s.last_error,
        "created_at": _iso(s.created_at),
        "updated_at": _iso(s.updated_at),
        "started_at": _iso(s.started_at),
        "completed_at": _iso(s.completed_at),
        "archived_at": _iso(s.archived_at),
        "is_terminal": SessionStatus(s.status) in TERMINAL,
    }


async def _load(
    db: AsyncSession, session_id: uuid.UUID, user: User
) -> DiagnosticSession:
    return await service.get_session_for(db, session_id, user)


def _stale() -> ConflictError:
    return ConflictError("The session changed while processing the request; reload and retry",
                         code="session_changed")


@router.get("")
async def list_sessions(
    user: User = Depends(_operator),
    db: AsyncSession = Depends(get_db),
    q: str | None = Query(default=None, max_length=100),
    status: str | None = Query(default=None, max_length=32),
    scope: Literal["active", "archived", "all"] = "active",
    limit: int = Query(default=100, ge=1, le=500),
) -> list[dict[str, Any]]:
    stmt = select(DiagnosticSession).order_by(DiagnosticSession.updated_at.desc()).limit(limit)
    if not has_permission(user.role, Permission.VIEW_ALL_SESSIONS):
        stmt = stmt.where(DiagnosticSession.owner_id == user.id)
    if scope == "active":
        stmt = stmt.where(DiagnosticSession.archived_at.is_(None))
    elif scope == "archived":
        stmt = stmt.where(DiagnosticSession.archived_at.is_not(None))
    if status:
        stmt = stmt.where(DiagnosticSession.status.in_([x.strip().upper() for x in status.split(",")]))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(DiagnosticSession.title.ilike(like),
                              DiagnosticSession.device_name.ilike(like),
                              DiagnosticSession.reported_symptoms.ilike(like)))
    return [serialize_session(s) for s in await db.scalars(stmt)]


@router.post("", status_code=201)
async def create_session(
    body: service.SessionCreate,
    user: User = Depends(_operator),
    db: AsyncSession = Depends(get_db),
    services: AppServices = Depends(get_services),
) -> dict[str, Any]:
    return serialize_session(await service.create_session(db, services, body, user))


@router.get("/{session_id}")
async def get_session(
    session_id: uuid.UUID, user: User = Depends(_operator), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    s = await _load(db, session_id, user)
    pending = await db.scalar(
        select(TechnicianRequest).where(
            TechnicianRequest.session_id == s.id, TechnicianRequest.status == "pending"
        ).order_by(TechnicianRequest.created_at)
    )
    diagnosis = await db.scalar(
        select(Diagnosis).where(Diagnosis.session_id == s.id, Diagnosis.superseded.is_(False))
    )
    hypotheses = await db.scalars(
        select(Hypothesis).where(Hypothesis.session_id == s.id).order_by(Hypothesis.key))
    observations = await db.scalars(
        select(Observation).where(Observation.session_id == s.id).order_by(Observation.created_at))
    repairs = await db.scalars(
        select(RepairRecommendation).where(RepairRecommendation.session_id == s.id)
        .order_by(RepairRecommendation.created_at))
    report_version = await db.scalar(
        select(func.max(DiagnosticReport.version)).where(DiagnosticReport.session_id == s.id))
    return {
        "session": serialize_session(s),
        "pending_request": serialize_request(pending) if pending else None,
        "diagnosis": None if diagnosis is None else {
            "id": str(diagnosis.id), "outcome": diagnosis.outcome, "summary": diagnosis.summary,
            "root_cause": diagnosis.root_cause, "confidence": diagnosis.confidence,
            "faulty_components": diagnosis.faulty_components,
            "supporting_evidence": diagnosis.supporting_evidence,
            "alternative_explanations": diagnosis.alternative_explanations,
            "remaining_uncertainties": diagnosis.remaining_uncertainties,
            "created_at": _iso(diagnosis.created_at), "generated_by": "model",
        },
        "hypotheses": [
            {"key": h.key, "title": h.title, "description": h.description, "status": h.status,
             "likelihood": h.likelihood, "rationale": h.rationale,
             "evidence_measurement_ids": h.evidence_measurement_ids, "updated_at": _iso(h.updated_at)}
            for h in hypotheses
        ],
        "observations": [
            {"id": str(o.id), "statement": o.statement, "basis": o.basis, "source": o.source,
             "measurement_ids": o.measurement_ids, "created_at": _iso(o.created_at)}
            for o in observations
        ],
        "repairs": [
            {"id": str(r.id), "actions": r.actions, "verification_steps": r.verification_steps,
             "safety_notes": r.safety_notes, "created_at": _iso(r.created_at)}
            for r in repairs
        ],
        "latest_report_version": report_version,
    }


async def _lifecycle(action, session_id, user, db, services) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    s = await _load(db, session_id, user)
    try:
        await action(db, services, s, user)
    except StaleDataError as exc:
        await db.rollback()
        raise _stale() from exc
    return serialize_session(s)


@router.post("/{session_id}/start")
async def start(session_id: uuid.UUID, user: User = Depends(_operator),
                db: AsyncSession = Depends(get_db),
                services: AppServices = Depends(get_services)) -> dict[str, Any]:
    return await _lifecycle(service.start_session, session_id, user, db, services)


@router.post("/{session_id}/pause")
async def pause(session_id: uuid.UUID, user: User = Depends(_operator),
                db: AsyncSession = Depends(get_db),
                services: AppServices = Depends(get_services)) -> dict[str, Any]:
    return await _lifecycle(service.pause_session, session_id, user, db, services)


@router.post("/{session_id}/resume")
async def resume(session_id: uuid.UUID, user: User = Depends(_operator),
                 db: AsyncSession = Depends(get_db),
                 services: AppServices = Depends(get_services)) -> dict[str, Any]:
    return await _lifecycle(service.resume_session, session_id, user, db, services)


@router.post("/{session_id}/cancel")
async def cancel(session_id: uuid.UUID, user: User = Depends(_operator),
                 db: AsyncSession = Depends(get_db),
                 services: AppServices = Depends(get_services)) -> dict[str, Any]:
    return await _lifecycle(service.cancel_session, session_id, user, db, services)


@router.post("/{session_id}/archive")
async def archive(session_id: uuid.UUID, user: User = Depends(_operator),
                  db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    s = await _load(db, session_id, user)
    service.ensure_operator(s, user)
    if SessionStatus(s.status) not in TERMINAL and s.status != SessionStatus.CREATED.value:
        raise ConflictError("Only closed or never-started sessions can be archived")
    s.archived_at = utcnow()
    await db.commit()
    return serialize_session(s)


@router.post("/{session_id}/unarchive")
async def unarchive(session_id: uuid.UUID, user: User = Depends(_operator),
                    db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    s = await _load(db, session_id, user)
    service.ensure_operator(s, user)
    s.archived_at = None
    await db.commit()
    return serialize_session(s)


@router.post("/{session_id}/notes", status_code=201)
async def add_note(session_id: uuid.UUID, body: service.NoteBody, user: User = Depends(_operator),
                   db: AsyncSession = Depends(get_db),
                   services: AppServices = Depends(get_services)) -> dict[str, str]:
    s = await _load(db, session_id, user)
    try:
        await service.add_note(db, services, s, user, body.text)
    except StaleDataError as exc:
        await db.rollback()
        raise _stale() from exc
    return {"status": "recorded"}


@router.post("/{session_id}/requests/{request_id}/respond")
async def respond_to_request(
    session_id: uuid.UUID,
    request_id: uuid.UUID,
    body: TechnicianResponse,
    user: User = Depends(_operator),
    db: AsyncSession = Depends(get_db),
    services: AppServices = Depends(get_services),
) -> dict[str, Any]:
    s = await _load(db, session_id, user)
    try:
        request = await respond(db, services, s, request_id, body, user)
    except StaleDataError as exc:
        await db.rollback()
        raise _stale() from exc
    return serialize_request(request)


@router.get("/{session_id}/requests")
async def list_requests(session_id: uuid.UUID, user: User = Depends(_operator),
                        db: AsyncSession = Depends(get_db)) -> list[dict[str, Any]]:
    s = await _load(db, session_id, user)
    rows = await db.scalars(select(TechnicianRequest).where(TechnicianRequest.session_id == s.id)
                            .order_by(TechnicianRequest.created_at))
    return [serialize_request(r) for r in rows]


@router.get("/{session_id}/events")
async def list_events(
    session_id: uuid.UUID,
    user: User = Depends(_operator),
    db: AsyncSession = Depends(get_db),
    after: int = Query(default=0, ge=0),
    limit: int = Query(default=500, ge=1, le=2000),
) -> list[dict[str, Any]]:
    s = await _load(db, session_id, user)
    rows = await db.scalars(
        select(SessionEvent)
        .where(SessionEvent.session_id == s.id, SessionEvent.sequence > after)
        .order_by(SessionEvent.sequence).limit(limit)
    )
    return [serialize_event(e) for e in rows]


@router.get("/{session_id}/measurements")
async def measurements(session_id: uuid.UUID, user: User = Depends(_operator),
                       db: AsyncSession = Depends(get_db)) -> list[dict[str, Any]]:
    s = await _load(db, session_id, user)
    return [serialize_measurement(m) for m in await list_measurements(db, s.id)]


@router.get("/{session_id}/measurements/{measurement_id}")
async def measurement_detail(session_id: uuid.UUID, measurement_id: uuid.UUID,
                             user: User = Depends(_operator),
                             db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    s = await _load(db, session_id, user)
    m = await db.get(Measurement, measurement_id)
    if m is None or m.session_id != s.id:
        raise NotFoundError("Measurement not found")
    data = serialize_measurement(m)
    data["raw_response"] = m.raw_response
    return data


@router.get("/{session_id}/tool-invocations")
async def tool_invocations(session_id: uuid.UUID, user: User = Depends(_operator),
                           db: AsyncSession = Depends(get_db)) -> list[dict[str, Any]]:
    s = await _load(db, session_id, user)
    rows = await db.scalars(select(ToolInvocation).where(ToolInvocation.session_id == s.id)
                            .order_by(ToolInvocation.model_turn, ToolInvocation.call_index))
    return [
        {"id": str(i.id), "model_turn": i.model_turn, "call_index": i.call_index,
         "tool_name": i.tool_name, "arguments": i.arguments, "status": i.status,
         "result": i.result, "error": i.error, "created_at": _iso(i.created_at),
         "completed_at": _iso(i.completed_at)}
        for i in rows
    ]


async def _latest_report(db: AsyncSession, session_id: uuid.UUID) -> DiagnosticReport | None:
    return await db.scalar(
        select(DiagnosticReport).where(DiagnosticReport.session_id == session_id)
        .order_by(DiagnosticReport.version.desc()).limit(1)
    )


def _serialize_report(r: DiagnosticReport) -> dict[str, Any]:
    return {"id": str(r.id), "session_id": str(r.session_id), "version": r.version,
            "format_version": r.format_version, "generated_at": _iso(r.generated_at),
            "content": r.content}


@router.get("/{session_id}/report")
async def get_report(session_id: uuid.UUID, user: User = Depends(_operator),
                     db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    s = await _load(db, session_id, user)
    report = await _latest_report(db, s.id)
    if report is None:
        raise NotFoundError("No report has been generated for this session", code="report_not_found")
    return _serialize_report(report)


@router.post("/{session_id}/report", status_code=201)
async def create_report(session_id: uuid.UUID, user: User = Depends(_operator),
                        db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    s = await _load(db, session_id, user)
    if s.status == SessionStatus.CREATED.value:
        raise ConflictError("Start the session before generating a report")
    report = await generate_report(db, s, generated_by=user.id)
    await db.commit()
    return _serialize_report(report)


@router.get("/{session_id}/report/export", response_model=None)
async def export_report(
    session_id: uuid.UUID,
    format: Literal["markdown", "json"] = "markdown",
    user: User = Depends(_operator),
    db: AsyncSession = Depends(get_db),
) -> PlainTextResponse | dict[str, Any]:
    s = await _load(db, session_id, user)
    report = await _latest_report(db, s.id)
    if report is None:
        raise NotFoundError("No report has been generated for this session", code="report_not_found")
    if format == "json":
        return report.content
    return PlainTextResponse(render_markdown(report.content), media_type="text/markdown")
