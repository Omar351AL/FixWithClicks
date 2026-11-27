from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow
from app.database.base import Base, Timestamps, UUIDPrimaryKey

_SESSION_FK = "diagnostic_sessions.id"


class TechnicianRequest(UUIDPrimaryKey, Base):
    """An instruction the technician must act on (probe placement, action, input).

    A request can be answered exactly once; this is what prevents duplicate physical
    actions when the desktop retries or reconnects.
    """

    __tablename__ = "technician_requests"

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(_SESSION_FK, ondelete="CASCADE"), index=True
    )
    tool_invocation_id: Mapped[uuid.UUID | None] = mapped_column(default=None)
    kind: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(200))
    instruction: Mapped[str] = mapped_column(Text)
    details: Mapped[dict[str, Any]] = mapped_column(default=dict)
    status: Mapped[str] = mapped_column(String(16), index=True, default="pending")
    response: Mapped[dict[str, Any] | None] = mapped_column(default=None)
    responded_by: Mapped[uuid.UUID | None] = mapped_column(default=None)
    responded_at: Mapped[datetime | None] = mapped_column(default=None)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class Hypothesis(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "hypotheses"
    __table_args__ = (UniqueConstraint("session_id", "key"),)

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(_SESSION_FK, ondelete="CASCADE"), index=True
    )
    key: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text, default=None)
    status: Mapped[str] = mapped_column(String(16))
    likelihood: Mapped[str] = mapped_column(String(8))
    rationale: Mapped[str | None] = mapped_column(Text, default=None)
    evidence_measurement_ids: Mapped[list[Any]] = mapped_column(default=list)


class Observation(UUIDPrimaryKey, Base):
    __tablename__ = "observations"

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(_SESSION_FK, ondelete="CASCADE"), index=True
    )
    statement: Mapped[str] = mapped_column(Text)
    #: observed | confirmed_fact | interpretation
    basis: Mapped[str] = mapped_column(String(24))
    source: Mapped[str] = mapped_column(String(16))
    measurement_ids: Mapped[list[Any]] = mapped_column(default=list)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class Diagnosis(UUIDPrimaryKey, Base):
    """Model-submitted diagnostic conclusion. Always labelled as model-generated."""

    __tablename__ = "diagnoses"

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(_SESSION_FK, ondelete="CASCADE"), index=True
    )
    outcome: Mapped[str] = mapped_column(String(24))
    summary: Mapped[str] = mapped_column(Text)
    root_cause: Mapped[str | None] = mapped_column(Text, default=None)
    confidence: Mapped[str] = mapped_column(String(8))
    faulty_components: Mapped[list[Any]] = mapped_column(default=list)
    supporting_evidence: Mapped[list[Any]] = mapped_column(default=list)
    alternative_explanations: Mapped[list[Any]] = mapped_column(default=list)
    remaining_uncertainties: Mapped[list[Any]] = mapped_column(default=list)
    superseded: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class RepairRecommendation(UUIDPrimaryKey, Base):
    __tablename__ = "repair_recommendations"

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(_SESSION_FK, ondelete="CASCADE"), index=True
    )
    actions: Mapped[list[Any]] = mapped_column(default=list)
    verification_steps: Mapped[list[Any]] = mapped_column(default=list)
    safety_notes: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
