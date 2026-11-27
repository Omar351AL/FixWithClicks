"""Session lifecycle: create, start, pause, resume, cancel, archive, notes, recovery."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.model_management.models import ModelConfiguration
from app.ai.model_management.service import get_default_configuration
from app.ai.orchestration.context import initial_context_text
from app.ai.orchestration.orchestrator import append_message, set_status
from app.ai.prompts.registry import CURRENT_DIAGNOSTIC_PROMPT
from app.ai.providers.base import Message, MessageRole
from app.api.services import AppServices
from app.authentication.models import User
from app.authorization.roles import Permission, has_permission
from app.core.errors import ConflictError, NotFoundError, PermissionDeniedError, ValidationFailedError
from app.core.time import utcnow
from app.diagnostics.models import TechnicianRequest
from app.instruments.service import MANUAL_ENTRY_ID, SIMULATED_DMM_ID
from app.sessions.models import DiagnosticSession, ToolInvocation
from app.sessions.state_machine import TERMINAL, SessionStatus
from app.sessions.timeline import SessionTimeline
from fwc_simulator import PhysicalState, get_scenario


class SessionCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    device_name: str = Field(min_length=1, max_length=200)
    board_identifier: str | None = Field(default=None, max_length=120)
    device_description: str | None = Field(default=None, max_length=4000)
    reported_symptoms: str = Field(min_length=5, max_length=4000)
    instrument_mode: Literal["simulated", "manual"]
    simulator_scenario_id: str | None = Field(default=None, max_length=32)
    model_configuration_id: uuid.UUID | None = None
    instruction_language: Literal["en", "ar"] = "en"

    @model_validator(mode="after")
    def _scenario_rules(self) -> SessionCreate:
        if self.instrument_mode == "simulated" and not self.simulator_scenario_id:
            raise ValueError("simulator_scenario_id is required for simulated sessions")
        if self.instrument_mode == "manual" and self.simulator_scenario_id:
            raise ValueError("simulator_scenario_id is only allowed for simulated sessions")
        return self


class NoteBody(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


async def get_session_for(
    db: AsyncSession, session_id: uuid.UUID, user: User, *, for_update: bool = False
) -> DiagnosticSession:
    session = await db.get(DiagnosticSession, session_id, populate_existing=for_update)
    if session is None:
        raise NotFoundError("Session not found", code="session_not_found")
    if session.owner_id != user.id and not has_permission(user.role, Permission.VIEW_ALL_SESSIONS):
        raise NotFoundError("Session not found", code="session_not_found")
    return session


def ensure_operator(session: DiagnosticSession, user: User) -> None:
    """Only the owner (or an administrator) may operate a session."""
    if session.owner_id != user.id and not has_permission(user.role, Permission.VIEW_ALL_SESSIONS):
        raise PermissionDeniedError("Only the session owner can operate this session")


async def create_session(
    db: AsyncSession, services: AppServices, body: SessionCreate, user: User
) -> DiagnosticSession:
    if body.model_configuration_id:
        cfg = await db.get(ModelConfiguration, body.model_configuration_id)
        if cfg is None or not cfg.enabled:
            raise ValidationFailedError("The selected model configuration is not available")
    else:
        cfg = await get_default_configuration(db)
        if cfg is None:
            raise ValidationFailedError(
                "No default AI model is configured. An administrator must add one under "
                "Administration > AI models.",
                code="no_model_configured",
            )
    board_state: dict[str, Any] = {}
    board_identifier = body.board_identifier
    if body.instrument_mode == "simulated":
        try:
            scenario = get_scenario(body.simulator_scenario_id or "")
        except KeyError as exc:
            raise ValidationFailedError("Unknown simulator scenario") from exc
        board_state = PhysicalState(powered=scenario.initially_powered).to_dict()
        board_identifier = scenario.board_id
        instrument_id = SIMULATED_DMM_ID
    else:
        instrument_id = MANUAL_ENTRY_ID
    session = DiagnosticSession(
        owner_id=user.id,
        title=body.title,
        device_name=body.device_name,
        board_identifier=board_identifier,
        device_description=body.device_description,
        reported_symptoms=body.reported_symptoms,
        status=SessionStatus.CREATED.value,
        instrument_mode=body.instrument_mode,
        instrument_id=instrument_id,
        simulator_scenario_id=body.simulator_scenario_id,
        board_state=board_state,
        model_configuration_id=cfg.id,
        provider=cfg.provider,
        model_identifier=cfg.model_identifier,
        model_display_name=cfg.display_name,
        instruction_language=body.instruction_language,
    )
    db.add(session)
    await db.flush()
    timeline = SessionTimeline(db, services.bus)
    timeline.record(session, "session.created", f"Session created by {user.display_name}",
                    actor="technician",
                    payload={"instrument_mode": body.instrument_mode, "model": cfg.display_name})
    await db.commit()
    timeline.publish()
    return session


async def start_session(
    db: AsyncSession, services: AppServices, session: DiagnosticSession, user: User
) -> None:
    ensure_operator(session, user)
    if session.status != SessionStatus.CREATED.value:
        raise ConflictError("Session was already started", code="invalid_session_transition")
    timeline = SessionTimeline(db, services.bus)
    session.prompt_version = CURRENT_DIAGNOSTIC_PROMPT
    session.started_at = utcnow()
    set_status(session, SessionStatus.ANALYZING)
    append_message(db, session, Message(role=MessageRole.USER,
                                        text=initial_context_text(session, services.instruments)))
    timeline.record(session, "session.started", "Diagnosis started", actor="technician",
                    payload={"prompt_version": session.prompt_version})
    await db.commit()
    timeline.publish()
    services.runner.schedule(session.id)


async def pause_session(
    db: AsyncSession, services: AppServices, session: DiagnosticSession, user: User
) -> None:
    ensure_operator(session, user)
    await services.runner.cancel(session.id)
    await db.refresh(session)
    timeline = SessionTimeline(db, services.bus)
    set_status(session, SessionStatus.PAUSED, timeline, f"Paused by {user.display_name}")
    await db.commit()
    timeline.publish()


async def _derive_resume_status(db: AsyncSession, session: DiagnosticSession) -> SessionStatus:
    pending = await db.scalar(
        select(TechnicianRequest).where(
            TechnicianRequest.session_id == session.id, TechnicianRequest.status == "pending"
        )
    )
    if pending is not None:
        if pending.kind == "manual_measurement":
            return SessionStatus.WAITING_FOR_MEASUREMENT
        if pending.kind == "review_conclusion":
            return SessionStatus.REVIEWING_RESULTS
        return SessionStatus.WAITING_FOR_TECHNICIAN
    open_invocation = await db.scalar(
        select(ToolInvocation.id).where(
            ToolInvocation.session_id == session.id,
            ToolInvocation.status.in_(("pending", "awaiting_resume")),
        ).limit(1)
    )
    return SessionStatus.EXECUTING_TOOL if open_invocation else SessionStatus.ANALYZING


async def resume_session(
    db: AsyncSession, services: AppServices, session: DiagnosticSession, user: User
) -> None:
    ensure_operator(session, user)
    if session.status not in (SessionStatus.PAUSED.value, SessionStatus.FAILED.value):
        raise ConflictError("Only paused or failed sessions can be resumed",
                            code="invalid_session_transition")
    target = await _derive_resume_status(db, session)
    timeline = SessionTimeline(db, services.bus)
    session.consecutive_text_turns = 0
    set_status(session, target)
    timeline.record(session, "session.resumed", f"Resumed by {user.display_name}", actor="technician")
    await db.commit()
    timeline.publish()
    if target in (SessionStatus.ANALYZING, SessionStatus.EXECUTING_TOOL):
        services.runner.schedule(session.id)


async def cancel_session(
    db: AsyncSession, services: AppServices, session: DiagnosticSession, user: User
) -> None:
    ensure_operator(session, user)
    await services.runner.cancel(session.id)
    await db.refresh(session)
    if SessionStatus(session.status) in TERMINAL:
        raise ConflictError("Session is already closed", code="invalid_session_transition")
    timeline = SessionTimeline(db, services.bus)
    set_status(session, SessionStatus.CANCELLED, timeline, f"Cancelled by {user.display_name}")
    session.completed_at = utcnow()
    await db.execute(
        update(TechnicianRequest)
        .where(TechnicianRequest.session_id == session.id, TechnicianRequest.status == "pending")
        .values(status="cancelled")
    )
    await db.execute(
        update(ToolInvocation)
        .where(ToolInvocation.session_id == session.id,
               ToolInvocation.status.in_(("pending", "awaiting_resume", "waiting_technician")))
        .values(status="cancelled")
    )
    await db.commit()
    timeline.publish()


async def add_note(
    db: AsyncSession, services: AppServices, session: DiagnosticSession, user: User, text: str
) -> None:
    ensure_operator(session, user)
    if SessionStatus(session.status) in TERMINAL:
        raise ConflictError("Notes cannot be added to a closed session")
    if session.status == SessionStatus.CREATED.value:
        raise ConflictError("Start the session before adding notes")
    timeline = SessionTimeline(db, services.bus)
    append_message(db, session, Message(role=MessageRole.USER, text=f"Technician note: {text}"))
    timeline.record(session, "technician.note", text, actor="technician")
    await db.commit()
    timeline.publish()


async def recover_interrupted_sessions(services: AppServices) -> int:
    """At start-up, pause sessions that were running when the process stopped.

    Nothing is re-executed automatically: the technician resumes explicitly, so physical
    actions and measurements are never repeated without a person deciding to.
    """
    count = 0
    async with services.session_factory() as db:
        rows = await db.scalars(
            select(DiagnosticSession).where(
                DiagnosticSession.status.in_(
                    (SessionStatus.ANALYZING.value, SessionStatus.EXECUTING_TOOL.value)
                )
            )
        )
        for session in rows:
            timeline = SessionTimeline(db, services.bus)
            set_status(session, SessionStatus.PAUSED, timeline,
                       "Interrupted by a server restart. Resume to continue.")
            count += 1
        await db.commit()
    return count
