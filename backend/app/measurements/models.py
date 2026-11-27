from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow
from app.database.base import Base, UUIDPrimaryKey


class Measurement(UUIDPrimaryKey, Base):
    """A single structured, traceable measurement.

    ``source_type`` distinguishes real instrument, manual entry, simulated and imported
    readings. ``display_value`` preserves the reading exactly as shown or entered;
    ``value`` is normalised to the SI ``unit``.
    """

    __tablename__ = "measurements"

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("diagnostic_sessions.id", ondelete="CASCADE"), index=True
    )
    sequence: Mapped[int] = mapped_column()
    tool_invocation_id: Mapped[uuid.UUID | None] = mapped_column(default=None)
    instrument_id: Mapped[str] = mapped_column(String(64))
    source_type: Mapped[str] = mapped_column(String(24))
    measurement_type: Mapped[str] = mapped_column(String(24))
    mode: Mapped[str | None] = mapped_column(String(32), default=None)
    channel: Mapped[str | None] = mapped_column(String(16), default=None)
    value: Mapped[float | None] = mapped_column(default=None)
    unit: Mapped[str] = mapped_column(String(16))
    display_value: Mapped[str] = mapped_column(String(48))
    overload: Mapped[bool] = mapped_column(default=False)
    continuity: Mapped[bool | None] = mapped_column(default=None)
    instrument_range: Mapped[str | None] = mapped_column(String(32), default=None)
    positive_probe: Mapped[dict[str, Any]] = mapped_column(default=dict)
    negative_probe: Mapped[dict[str, Any]] = mapped_column(default=dict)
    reference_node: Mapped[str | None] = mapped_column(String(64), default=None)
    component: Mapped[str | None] = mapped_column(String(32), default=None)
    pin: Mapped[str | None] = mapped_column(String(16), default=None)
    purpose: Mapped[str | None] = mapped_column(String(500), default=None)
    uncertainty: Mapped[dict[str, Any] | None] = mapped_column(default=None)
    quality: Mapped[str] = mapped_column(String(32), default="ok")
    raw_response: Mapped[dict[str, Any] | None] = mapped_column(default=None)
    calibration: Mapped[dict[str, Any] | None] = mapped_column(default=None)
    power_state: Mapped[str] = mapped_column(String(16))
    board_state_revision: Mapped[int] = mapped_column(default=0)
    measured_at: Mapped[datetime] = mapped_column(default=utcnow)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
