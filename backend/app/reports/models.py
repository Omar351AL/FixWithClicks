from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow
from app.database.base import Base, UUIDPrimaryKey


class DiagnosticReport(UUIDPrimaryKey, Base):
    """Immutable snapshot of a structured diagnostic report (one row per version)."""

    __tablename__ = "diagnostic_reports"
    __table_args__ = (UniqueConstraint("session_id", "version"),)

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("diagnostic_sessions.id", ondelete="CASCADE"), index=True
    )
    version: Mapped[int] = mapped_column()
    format_version: Mapped[str] = mapped_column(default="1")
    generated_at: Mapped[datetime] = mapped_column(default=utcnow)
    generated_by: Mapped[uuid.UUID | None] = mapped_column(default=None)
    content: Mapped[dict[str, Any]] = mapped_column(default=dict)
