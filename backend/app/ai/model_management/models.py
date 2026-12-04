from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow
from app.database.base import Base, Timestamps, UUIDPrimaryKey


class ModelConfiguration(UUIDPrimaryKey, Timestamps, Base):
    """An administrator-defined AI model configuration (provider + model + limits).

    ``api_key_ciphertext`` is Fernet-encrypted; only ``api_key_hint`` is ever returned.
    """

    __tablename__ = "model_configurations"

    provider: Mapped[str] = mapped_column(String(32), index=True)
    display_name: Mapped[str] = mapped_column(String(120))
    model_identifier: Mapped[str] = mapped_column(String(160))
    enabled: Mapped[bool] = mapped_column(default=True)
    is_default: Mapped[bool] = mapped_column(default=False)
    capabilities: Mapped[list[Any]] = mapped_column(default=list)
    max_output_tokens: Mapped[int] = mapped_column(default=2048)
    temperature: Mapped[float | None] = mapped_column(default=None)
    top_p: Mapped[float | None] = mapped_column(default=None)
    timeout_seconds: Mapped[int] = mapped_column(default=60)
    max_retries: Mapped[int] = mapped_column(default=2)
    api_key_ciphertext: Mapped[str | None] = mapped_column(Text, default=None)
    api_key_hint: Mapped[str | None] = mapped_column(String(16), default=None)
    #: Endpoint for providers that take one (OpenAI-compatible); validated against SSRF.
    base_url: Mapped[str | None] = mapped_column(String(300), default=None)
    notes: Mapped[str | None] = mapped_column(Text, default=None)
    last_test_at: Mapped[datetime | None] = mapped_column(default=None)
    last_test_outcome: Mapped[str | None] = mapped_column(String(32), default=None)
    last_test_message: Mapped[str | None] = mapped_column(Text, default=None)
    created_by: Mapped[uuid.UUID | None] = mapped_column(default=None)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(default=None)


class ModelConfigurationRevision(UUIDPrimaryKey, Base):
    """History of configuration changes. Snapshots never contain credentials."""

    __tablename__ = "model_configuration_revisions"

    configuration_id: Mapped[uuid.UUID] = mapped_column(index=True)
    revision: Mapped[int] = mapped_column()
    change_type: Mapped[str] = mapped_column(String(32))
    changed_at: Mapped[datetime] = mapped_column(default=utcnow)
    changed_by: Mapped[uuid.UUID | None] = mapped_column(default=None)
    changed_by_username: Mapped[str | None] = mapped_column(String(64), default=None)
    snapshot: Mapped[dict[str, Any]] = mapped_column(default=dict)


class ProviderCallLog(UUIDPrimaryKey, Base):
    """One provider request: latency, token usage and normalised error information."""

    __tablename__ = "provider_call_logs"

    configuration_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("model_configurations.id", ondelete="SET NULL"), index=True, default=None
    )
    session_id: Mapped[uuid.UUID | None] = mapped_column(index=True, default=None)
    provider: Mapped[str] = mapped_column(String(32))
    model_identifier: Mapped[str] = mapped_column(String(160))
    purpose: Mapped[str] = mapped_column(String(32))
    started_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    duration_ms: Mapped[int] = mapped_column(default=0)
    outcome: Mapped[str] = mapped_column(String(16))
    error_kind: Mapped[str | None] = mapped_column(String(32), default=None)
    error_message: Mapped[str | None] = mapped_column(Text, default=None)
    input_tokens: Mapped[int | None] = mapped_column(default=None)
    output_tokens: Mapped[int | None] = mapped_column(default=None)
    total_tokens: Mapped[int | None] = mapped_column(default=None)
