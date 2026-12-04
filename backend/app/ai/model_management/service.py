"""Model configuration management: CRUD, credentials, defaults, testing and usage logs."""

from __future__ import annotations

import time
import uuid
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.model_management.models import (
    ModelConfiguration,
    ModelConfigurationRevision,
    ProviderCallLog,
)
from app.ai.providers.base import AIProvider, ProviderError, ProviderErrorKind, Usage
from app.ai.providers.endpoint_security import ensure_public_endpoint, normalise_base_url
from app.ai.providers.registry import PROVIDERS, create_provider
from app.authentication.models import User
from app.configuration import Settings
from app.core.credentials import (
    CredentialCipher,
    CredentialDecryptionError,
    CredentialEncryptionUnavailableError,
)
from app.core.errors import ServiceUnavailableError, ValidationFailedError
from app.core.time import utcnow

MODEL_ID_PATTERN = r"^[A-Za-z0-9._\-/:]{1,160}$"


class ModelConfigurationCreate(BaseModel):
    provider: str = Field(min_length=2, max_length=32)
    display_name: str = Field(min_length=1, max_length=120)
    model_identifier: str = Field(pattern=MODEL_ID_PATTERN)
    enabled: bool = True
    capabilities: list[str] | None = None
    max_output_tokens: int = Field(default=2048, ge=64, le=65536)
    temperature: float | None = Field(default=0.2, ge=0.0, le=2.0)
    top_p: float | None = Field(default=None, ge=0.0, le=1.0)
    timeout_seconds: int = Field(default=60, ge=5, le=600)
    max_retries: int = Field(default=2, ge=0, le=5)
    api_key: str | None = Field(default=None, min_length=8, max_length=512)
    base_url: str | None = Field(default=None, max_length=300)
    notes: str | None = Field(default=None, max_length=1000)


class ModelConfigurationUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    model_identifier: str | None = Field(default=None, pattern=MODEL_ID_PATTERN)
    enabled: bool | None = None
    capabilities: list[str] | None = None
    max_output_tokens: int | None = Field(default=None, ge=64, le=65536)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    top_p: float | None = Field(default=None, ge=0.0, le=1.0)
    timeout_seconds: int | None = Field(default=None, ge=5, le=600)
    max_retries: int | None = Field(default=None, ge=0, le=5)
    api_key: str | None = Field(default=None, min_length=8, max_length=512)
    clear_api_key: bool = False
    base_url: str | None = Field(default=None, max_length=300)
    notes: str | None = Field(default=None, max_length=1000)


_SNAPSHOT_FIELDS = (
    "provider", "display_name", "model_identifier", "enabled", "is_default", "capabilities",
    "max_output_tokens", "temperature", "top_p", "timeout_seconds", "max_retries", "notes", "base_url",
)


def snapshot(cfg: ModelConfiguration) -> dict[str, Any]:
    data = {f: getattr(cfg, f) for f in _SNAPSHOT_FIELDS}
    data["has_credential"] = cfg.api_key_ciphertext is not None
    data["credential_hint"] = cfg.api_key_hint
    return data


def serialize_configuration(cfg: ModelConfiguration, *, admin: bool) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": str(cfg.id),
        "provider": cfg.provider,
        "provider_display_name": (
            PROVIDERS[cfg.provider].display_name if cfg.provider in PROVIDERS else cfg.provider
        ),
        "display_name": cfg.display_name,
        "model_identifier": cfg.model_identifier,
        "enabled": cfg.enabled,
        "is_default": cfg.is_default,
        "capabilities": cfg.capabilities,
        "base_url": cfg.base_url,
    }
    if admin:
        data.update(
            {
                "max_output_tokens": cfg.max_output_tokens,
                "temperature": cfg.temperature,
                "top_p": cfg.top_p,
                "timeout_seconds": cfg.timeout_seconds,
                "max_retries": cfg.max_retries,
                "has_api_key": cfg.api_key_ciphertext is not None,
                "api_key_hint": cfg.api_key_hint,
                "notes": cfg.notes,
                "last_test_at": cfg.last_test_at.isoformat() if cfg.last_test_at else None,
                "last_test_outcome": cfg.last_test_outcome,
                "last_test_message": cfg.last_test_message,
                "created_at": cfg.created_at.isoformat(),
                "updated_at": cfg.updated_at.isoformat(),
            }
        )
    return data


def _validate_provider(provider: str, settings: Settings) -> None:
    descriptor = PROVIDERS.get(provider)
    if descriptor is None:
        raise ValidationFailedError(f"Unknown provider '{provider}'")
    if not descriptor.implemented:
        raise ValidationFailedError(f"Provider '{descriptor.display_name}' is not implemented yet")
    if provider == "mock" and not settings.allow_mock_provider:
        raise ValidationFailedError("The mock provider is disabled on this server")


def _encrypt(cipher: CredentialCipher, api_key: str) -> tuple[str, str]:
    try:
        return cipher.encrypt(api_key), cipher.hint(api_key)
    except CredentialEncryptionUnavailableError as exc:
        raise ServiceUnavailableError(
            "Credential encryption is not configured on the server (FWC_CREDENTIAL_ENCRYPTION_KEYS)",
            code="credential_encryption_unavailable",
        ) from exc


async def _check_base_url(provider: str, base_url: str | None, settings: Settings) -> str | None:
    """Validate the endpoint of providers that take one; other providers never store one."""
    descriptor = PROVIDERS[provider]
    if not descriptor.requires_base_url:
        return None
    if not base_url:
        raise ValidationFailedError("A base URL is required for this provider")
    try:
        url = normalise_base_url(base_url, allow_private=settings.allow_private_provider_endpoints)
        await ensure_public_endpoint(url, allow_private=settings.allow_private_provider_endpoints)
    except ProviderError as exc:
        raise ValidationFailedError(exc.message, code="invalid_endpoint") from exc
    return url


async def _add_revision(db: AsyncSession, cfg: ModelConfiguration, change: str, user: User | None) -> None:
    last = await db.scalar(
        select(func.max(ModelConfigurationRevision.revision)).where(
            ModelConfigurationRevision.configuration_id == cfg.id
        )
    )
    db.add(
        ModelConfigurationRevision(
            configuration_id=cfg.id,
            revision=(last or 0) + 1,
            change_type=change,
            changed_by=user.id if user else None,
            changed_by_username=user.username if user else "cli",
            snapshot=snapshot(cfg),
        )
    )


def _require_key_if_enabled(cfg: ModelConfiguration) -> None:
    if cfg.enabled and PROVIDERS[cfg.provider].requires_api_key and cfg.api_key_ciphertext is None:
        raise ValidationFailedError("An API key is required before this configuration can be enabled")


async def create_configuration(
    db: AsyncSession, body: ModelConfigurationCreate, *, user: User | None, settings: Settings,
    cipher: CredentialCipher,
) -> ModelConfiguration:
    _validate_provider(body.provider, settings)
    descriptor = PROVIDERS[body.provider]
    base_url = await _check_base_url(body.provider, body.base_url, settings)
    temperature = body.temperature
    if not descriptor.supports_sampling or (
        "temperature" not in body.model_fields_set and body.provider != "gemini"
    ):
        temperature = None  # only send sampling parameters when explicitly chosen
    cfg = ModelConfiguration(
        provider=body.provider,
        display_name=body.display_name,
        model_identifier=body.model_identifier,
        enabled=body.enabled,
        capabilities=body.capabilities or sorted(c.value for c in descriptor.capabilities),
        max_output_tokens=body.max_output_tokens,
        temperature=temperature,
        top_p=body.top_p if descriptor.supports_sampling else None,
        base_url=base_url,
        timeout_seconds=body.timeout_seconds,
        max_retries=body.max_retries,
        notes=body.notes,
        created_by=user.id if user else None,
        updated_by=user.id if user else None,
    )
    if body.api_key:
        cfg.api_key_ciphertext, cfg.api_key_hint = _encrypt(cipher, body.api_key)
    _require_key_if_enabled(cfg)
    has_default = await db.scalar(
        select(ModelConfiguration.id).where(ModelConfiguration.is_default.is_(True))
    )
    if has_default is None and cfg.enabled:
        cfg.is_default = True
    db.add(cfg)
    await db.flush()
    await _add_revision(db, cfg, "created", user)
    return cfg


async def update_configuration(
    db: AsyncSession, cfg: ModelConfiguration, body: ModelConfigurationUpdate, *, user: User | None,
    cipher: CredentialCipher, settings: Settings,
) -> list[str]:
    changed: list[str] = []
    nullable = {"temperature", "top_p", "notes"}
    for name in ("display_name", "model_identifier", "enabled", "capabilities", "max_output_tokens",
                 "temperature", "top_p", "timeout_seconds", "max_retries", "notes"):
        value = getattr(body, name)
        explicit_null = value is None and name in nullable and name in body.model_fields_set
        if (value is not None or explicit_null) and value != getattr(cfg, name):
            setattr(cfg, name, value)
            changed.append(name)
    if not PROVIDERS[cfg.provider].supports_sampling:
        cfg.temperature = None
        cfg.top_p = None
    if "base_url" in body.model_fields_set:
        url = await _check_base_url(cfg.provider, body.base_url, settings)
        if url != cfg.base_url:
            cfg.base_url = url
            changed.append("base_url")
    if body.clear_api_key and cfg.api_key_ciphertext is not None:
        cfg.api_key_ciphertext = None
        cfg.api_key_hint = None
        changed.append("credential_cleared")
    if body.api_key:
        cfg.api_key_ciphertext, cfg.api_key_hint = _encrypt(cipher, body.api_key)
        changed.append("credential_replaced")
    if cfg.is_default and not cfg.enabled:
        cfg.is_default = False
        changed.append("is_default")
    _require_key_if_enabled(cfg)
    cfg.updated_by = user.id if user else None
    if changed:
        await _add_revision(db, cfg, "updated", user)
    return changed


async def set_default(db: AsyncSession, cfg: ModelConfiguration, user: User | None) -> None:
    if not cfg.enabled:
        raise ValidationFailedError("Only an enabled configuration can be the default")
    await db.execute(update(ModelConfiguration).values(is_default=False))
    cfg.is_default = True
    await _add_revision(db, cfg, "set_default", user)


async def delete_configuration(db: AsyncSession, cfg: ModelConfiguration, user: User) -> None:
    await _add_revision(db, cfg, "deleted", user)
    await db.delete(cfg)


async def get_default_configuration(db: AsyncSession) -> ModelConfiguration | None:
    return await db.scalar(
        select(ModelConfiguration).where(
            ModelConfiguration.is_default.is_(True), ModelConfiguration.enabled.is_(True)
        )
    )


def build_provider(
    cfg: ModelConfiguration, cipher: CredentialCipher, *, allow_private_endpoints: bool = False
) -> AIProvider:
    api_key = None
    if cfg.api_key_ciphertext:
        try:
            api_key = cipher.decrypt(cfg.api_key_ciphertext)
        except (CredentialDecryptionError, CredentialEncryptionUnavailableError) as exc:
            raise ProviderError(
                ProviderErrorKind.CONFIGURATION,
                "The stored API key cannot be decrypted with the server's current keys",
            ) from exc
    return create_provider(
        cfg.provider, api_key=api_key, timeout_seconds=cfg.timeout_seconds, base_url=cfg.base_url,
        allow_private_endpoints=allow_private_endpoints,
    )


def log_provider_call(
    db: AsyncSession,
    *,
    cfg: ModelConfiguration | None,
    provider: str,
    model_identifier: str,
    purpose: str,
    started: float,
    session_id: uuid.UUID | None = None,
    error: ProviderError | None = None,
    usage: Usage | None = None,
) -> ProviderCallLog:
    entry = ProviderCallLog(
        configuration_id=cfg.id if cfg else None,
        session_id=session_id,
        provider=provider,
        model_identifier=model_identifier,
        purpose=purpose,
        started_at=utcnow(),
        duration_ms=int((time.monotonic() - started) * 1000),
        outcome="error" if error else "success",
        error_kind=error.kind.value if error else None,
        error_message=error.message[:1000] if error else None,
        input_tokens=usage.input_tokens if usage else None,
        output_tokens=usage.output_tokens if usage else None,
        total_tokens=usage.total_tokens if usage else None,
    )
    db.add(entry)
    return entry


def serialize_call(c: ProviderCallLog) -> dict[str, Any]:
    return {
        "id": str(c.id),
        "configuration_id": str(c.configuration_id) if c.configuration_id else None,
        "session_id": str(c.session_id) if c.session_id else None,
        "provider": c.provider,
        "model_identifier": c.model_identifier,
        "purpose": c.purpose,
        "started_at": c.started_at.isoformat(),
        "duration_ms": c.duration_ms,
        "outcome": c.outcome,
        "error_kind": c.error_kind,
        "error_message": c.error_message,
        "input_tokens": c.input_tokens,
        "output_tokens": c.output_tokens,
        "total_tokens": c.total_tokens,
    }
