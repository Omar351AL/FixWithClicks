from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow
from app.database.base import Base, Timestamps, UUIDPrimaryKey


class DiagnosticSession(UUIDPrimaryKey, Timestamps, Base):
    """Aggregate root of a diagnostic session.

    ``status`` is driven only by :mod:`app.sessions.state_machine`; it is never derived
    from model-generated text. ``simulator_scenario_id`` identifies hidden simulator
    ground truth and must never be sent to a model.
    """

    __tablename__ = "diagnostic_sessions"

    #: Optimistic concurrency: every UPDATE checks and increments this column, so the
    #: orchestrator and API requests can never silently overwrite each other's changes.
    version: Mapped[int] = mapped_column(default=1)
    __mapper_args__ = {"version_id_col": version}

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    device_name: Mapped[str] = mapped_column(String(200))
    board_identifier: Mapped[str | None] = mapped_column(String(120), default=None)
    device_description: Mapped[str | None] = mapped_column(Text, default=None)
    reported_symptoms: Mapped[str] = mapped_column(Text)

    status: Mapped[str] = mapped_column(String(32), index=True)
    status_reason: Mapped[str | None] = mapped_column(Text, default=None)
    stage: Mapped[str] = mapped_column(String(32), default="intake")
    outcome: Mapped[str | None] = mapped_column(String(32), default=None)

    instrument_mode: Mapped[str] = mapped_column(String(16))
    instrument_id: Mapped[str] = mapped_column(String(64))
    simulator_scenario_id: Mapped[str | None] = mapped_column(String(32), default=None)
    power_state: Mapped[str] = mapped_column(String(16), default="unknown")
    board_state: Mapped[dict[str, Any]] = mapped_column(default=dict)
    board_state_revision: Mapped[int] = mapped_column(default=0)

    model_configuration_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("model_configurations.id", ondelete="SET NULL"), default=None
    )
    provider: Mapped[str | None] = mapped_column(String(32), default=None)
    model_identifier: Mapped[str | None] = mapped_column(String(160), default=None)
    model_display_name: Mapped[str | None] = mapped_column(String(120), default=None)
    prompt_version: Mapped[str | None] = mapped_column(String(32), default=None)
    instruction_language: Mapped[str] = mapped_column(String(8), default="en")

    model_turns: Mapped[int] = mapped_column(default=0)
    tool_calls_count: Mapped[int] = mapped_column(default=0)
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    consecutive_text_turns: Mapped[int] = mapped_column(default=0)
    measurement_sequence: Mapped[int] = mapped_column(default=0)
    event_sequence: Mapped[int] = mapped_column(default=0)
    message_sequence: Mapped[int] = mapped_column(default=0)
    last_error: Mapped[str | None] = mapped_column(Text, default=None)

    started_at: Mapped[datetime | None] = mapped_column(default=None)
    completed_at: Mapped[datetime | None] = mapped_column(default=None)
    archived_at: Mapped[datetime | None] = mapped_column(default=None)


class SessionEvent(UUIDPrimaryKey, Base):
    """Append-only, ordered timeline entry of a session."""

    __tablename__ = "session_events"
    __table_args__ = (UniqueConstraint("session_id", "sequence"),)

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("diagnostic_sessions.id", ondelete="CASCADE"), index=True
    )
    sequence: Mapped[int] = mapped_column()
    occurred_at: Mapped[datetime] = mapped_column(default=utcnow)
    event_type: Mapped[str] = mapped_column(String(48))
    actor: Mapped[str] = mapped_column(String(16))
    summary: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict[str, Any]] = mapped_column(default=dict)


class SessionMessage(UUIDPrimaryKey, Base):
    """Provider-neutral conversation history used to rebuild model context.

    Stores observable content only (text, tool calls, tool results). Hidden model
    reasoning is neither requested nor stored.
    """

    __tablename__ = "session_messages"
    __table_args__ = (UniqueConstraint("session_id", "sequence"),)

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("diagnostic_sessions.id", ondelete="CASCADE"), index=True
    )
    sequence: Mapped[int] = mapped_column()
    role: Mapped[str] = mapped_column(String(16))
    model_turn: Mapped[int] = mapped_column(default=0)
    content: Mapped[dict[str, Any]] = mapped_column(default=dict)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class ToolInvocation(UUIDPrimaryKey, Base):
    __tablename__ = "tool_invocations"
    __table_args__ = (UniqueConstraint("session_id", "model_turn", "call_index"),)

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("diagnostic_sessions.id", ondelete="CASCADE"), index=True
    )
    model_turn: Mapped[int] = mapped_column()
    call_index: Mapped[int] = mapped_column()
    provider_call_id: Mapped[str] = mapped_column(String(128))
    tool_name: Mapped[str] = mapped_column(String(64))
    arguments: Mapped[dict[str, Any]] = mapped_column(default=dict)
    status: Mapped[str] = mapped_column(String(24), index=True)
    result: Mapped[dict[str, Any] | None] = mapped_column(default=None)
    error: Mapped[str | None] = mapped_column(Text, default=None)
    reported_to_model: Mapped[bool] = mapped_column(default=False)
    technician_request_id: Mapped[uuid.UUID | None] = mapped_column(default=None)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(default=None)
    completed_at: Mapped[datetime | None] = mapped_column(default=None)
