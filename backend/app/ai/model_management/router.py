"""AI provider and model configuration API."""

from __future__ import annotations

import time
import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.model_management import service
from app.ai.model_management.models import (
    ModelConfiguration,
    ModelConfigurationRevision,
    ProviderCallLog,
)
from app.ai.providers.base import AIProvider, ProviderError
from app.ai.providers.registry import PROVIDERS, create_provider
from app.api.services import AppServices, client_ip, get_db, get_services
from app.audit.service import record_audit
from app.authentication.dependencies import get_current_user, require_permission
from app.authentication.models import User
from app.authorization.roles import Permission
from app.core.errors import NotFoundError, ValidationFailedError
from app.core.time import utcnow

router = APIRouter(tags=["ai-models"])
_admin = require_permission(Permission.MANAGE_MODELS)


class TestBody(BaseModel):
    generate: bool = False


class DiscoverBody(BaseModel):
    provider: str = Field(min_length=2, max_length=32)
    configuration_id: uuid.UUID | None = None
    api_key: str | None = Field(default=None, min_length=8, max_length=512)
    base_url: str | None = Field(default=None, max_length=300)


async def _get(db: AsyncSession, cfg_id: uuid.UUID) -> ModelConfiguration:
    cfg = await db.get(ModelConfiguration, cfg_id)
    if cfg is None:
        raise NotFoundError("Model configuration not found")
    return cfg


@router.get("/ai/providers")
async def list_providers(_: User = Depends(get_current_user)) -> list[dict[str, object]]:
    return [d.to_dict() for d in PROVIDERS.values()]


@router.get("/ai/models")
async def list_enabled_models(
    _: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> list[dict[str, Any]]:
    rows = await db.scalars(
        select(ModelConfiguration)
        .where(ModelConfiguration.enabled.is_(True))
        .order_by(ModelConfiguration.is_default.desc(), ModelConfiguration.display_name)
    )
    return [service.serialize_configuration(c, admin=False) for c in rows]


@router.get("/admin/model-configurations")
async def list_configurations(
    _: User = Depends(_admin), db: AsyncSession = Depends(get_db)
) -> list[dict[str, Any]]:
    rows = await db.scalars(select(ModelConfiguration).order_by(ModelConfiguration.created_at))
    return [service.serialize_configuration(c, admin=True) for c in rows]


@router.post("/admin/model-configurations", status_code=201)
async def create_configuration(
    body: service.ModelConfigurationCreate,
    request: Request,
    admin: User = Depends(_admin),
    db: AsyncSession = Depends(get_db),
    services: AppServices = Depends(get_services),
) -> dict[str, Any]:
    cfg = await service.create_configuration(
        db, body, user=admin, settings=services.settings, cipher=services.cipher
    )
    record_audit(db, action="ai.model_configuration_created", actor=admin,
                 target_type="model_configuration", target_id=str(cfg.id),
                 ip_address=client_ip(request),
                 details={"provider": cfg.provider, "model": cfg.model_identifier,
                          "credential_set": cfg.api_key_ciphertext is not None})
    await db.commit()
    return service.serialize_configuration(cfg, admin=True)


@router.patch("/admin/model-configurations/{cfg_id}")
async def update_configuration(
    cfg_id: uuid.UUID,
    body: service.ModelConfigurationUpdate,
    request: Request,
    admin: User = Depends(_admin),
    db: AsyncSession = Depends(get_db),
    services: AppServices = Depends(get_services),
) -> dict[str, Any]:
    cfg = await _get(db, cfg_id)
    changed = await service.update_configuration(
        db, cfg, body, user=admin, cipher=services.cipher, settings=services.settings
    )
    record_audit(db, action="ai.model_configuration_updated", actor=admin,
                 target_type="model_configuration", target_id=str(cfg.id),
                 ip_address=client_ip(request), details={"changed": changed})
    await db.commit()
    return service.serialize_configuration(cfg, admin=True)


@router.delete("/admin/model-configurations/{cfg_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_configuration(
    cfg_id: uuid.UUID, request: Request, admin: User = Depends(_admin), db: AsyncSession = Depends(get_db)
) -> Response:
    cfg = await _get(db, cfg_id)
    await service.delete_configuration(db, cfg, admin)
    record_audit(db, action="ai.model_configuration_deleted", actor=admin,
                 target_type="model_configuration", target_id=str(cfg_id), ip_address=client_ip(request))
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/admin/model-configurations/{cfg_id}/set-default")
async def set_default(
    cfg_id: uuid.UUID, request: Request, admin: User = Depends(_admin), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    cfg = await _get(db, cfg_id)
    await service.set_default(db, cfg, admin)
    record_audit(db, action="ai.default_model_changed", actor=admin,
                 target_type="model_configuration", target_id=str(cfg.id), ip_address=client_ip(request))
    await db.commit()
    return service.serialize_configuration(cfg, admin=True)


@router.post("/admin/model-configurations/{cfg_id}/test")
async def test_configuration(
    cfg_id: uuid.UUID,
    body: TestBody,
    request: Request,
    admin: User = Depends(_admin),
    db: AsyncSession = Depends(get_db),
    services: AppServices = Depends(get_services),
) -> dict[str, Any]:
    cfg = await _get(db, cfg_id)
    started = time.monotonic()
    provider: AIProvider | None = None
    try:
        provider = service.build_provider(
            cfg, services.cipher,
            allow_private_endpoints=services.settings.allow_private_provider_endpoints,
        )
        result = await provider.test_connection(cfg.model_identifier, generate=body.generate)
        ok, message, usage, error = result.ok, result.message, result.usage, None
    except ProviderError as exc:
        ok, message, usage, error = False, exc.message, None, exc
    finally:
        if provider is not None:
            await provider.aclose()
    cfg.last_test_at = utcnow()
    cfg.last_test_outcome = "success" if ok else "failure"
    cfg.last_test_message = message[:1000]
    service.log_provider_call(
        db, cfg=cfg, provider=cfg.provider, model_identifier=cfg.model_identifier,
        purpose="connection_test_generate" if body.generate else "connection_test",
        started=started, error=error, usage=usage,
    )
    record_audit(db, action="ai.model_configuration_tested", actor=admin,
                 outcome="success" if ok else "failure", target_type="model_configuration",
                 target_id=str(cfg.id), ip_address=client_ip(request),
                 details={"generate": body.generate})
    await db.commit()
    return {"ok": ok, "message": message, "tested_at": cfg.last_test_at.isoformat(),
            "usage": usage.__dict__ if usage else None}


@router.post("/admin/model-discovery")
async def discover_models(
    body: DiscoverBody,
    admin: User = Depends(_admin),
    db: AsyncSession = Depends(get_db),
    services: AppServices = Depends(get_services),
) -> dict[str, Any]:
    descriptor = PROVIDERS.get(body.provider)
    if descriptor is None or not descriptor.implemented:
        raise ValidationFailedError("Provider is not implemented")
    provider: AIProvider
    allow_private = services.settings.allow_private_provider_endpoints
    try:
        if body.configuration_id:
            provider = service.build_provider(
                await _get(db, body.configuration_id), services.cipher, allow_private_endpoints=allow_private
            )
        else:
            if descriptor.requires_api_key and not body.api_key:
                raise ValidationFailedError("An API key or an existing configuration is required")
            provider = create_provider(
                body.provider, api_key=body.api_key, timeout_seconds=30, base_url=body.base_url,
                allow_private_endpoints=allow_private,
            )
    except ProviderError as exc:
        return {"ok": False, "message": exc.message, "models": []}
    try:
        models = await provider.list_models()
    except ProviderError as exc:
        return {"ok": False, "message": exc.message, "models": []}
    finally:
        await provider.aclose()
    return {
        "ok": True,
        "message": f"{len(models)} models available",
        "models": [m.__dict__ for m in models if m.supports_generation],
    }


@router.get("/admin/model-configurations/{cfg_id}/revisions")
async def list_revisions(
    cfg_id: uuid.UUID, _: User = Depends(_admin), db: AsyncSession = Depends(get_db)
) -> list[dict[str, Any]]:
    rows = await db.scalars(
        select(ModelConfigurationRevision)
        .where(ModelConfigurationRevision.configuration_id == cfg_id)
        .order_by(ModelConfigurationRevision.revision.desc())
    )
    return [
        {"revision": r.revision, "change_type": r.change_type, "changed_at": r.changed_at.isoformat(),
         "changed_by": r.changed_by_username, "snapshot": r.snapshot}
        for r in rows
    ]


@router.get("/admin/provider-calls")
async def list_provider_calls(
    _: User = Depends(_admin),
    db: AsyncSession = Depends(get_db),
    configuration_id: uuid.UUID | None = None,
    errors_only: bool = False,
    limit: int = Query(default=100, ge=1, le=500),
) -> list[dict[str, Any]]:
    stmt = select(ProviderCallLog).order_by(ProviderCallLog.started_at.desc()).limit(limit)
    if configuration_id:
        stmt = stmt.where(ProviderCallLog.configuration_id == configuration_id)
    if errors_only:
        stmt = stmt.where(ProviderCallLog.outcome == "error")
    return [service.serialize_call(c) for c in await db.scalars(stmt)]


@router.get("/admin/usage-summary")
async def usage_summary(
    _: User = Depends(_admin), db: AsyncSession = Depends(get_db)
) -> list[dict[str, Any]]:
    stmt = (
        select(
            ProviderCallLog.configuration_id,
            ProviderCallLog.provider,
            ProviderCallLog.model_identifier,
            func.count().label("calls"),
            func.sum(case((ProviderCallLog.outcome == "error", 1), else_=0)).label("errors"),
            func.coalesce(func.sum(ProviderCallLog.input_tokens), 0).label("input_tokens"),
            func.coalesce(func.sum(ProviderCallLog.output_tokens), 0).label("output_tokens"),
            func.max(ProviderCallLog.started_at).label("last_call_at"),
        )
        .group_by(ProviderCallLog.configuration_id, ProviderCallLog.provider,
                  ProviderCallLog.model_identifier)
    )
    return [
        {
            "configuration_id": str(r.configuration_id) if r.configuration_id else None,
            "provider": r.provider,
            "model_identifier": r.model_identifier,
            "calls": int(r.calls),
            "errors": int(r.errors or 0),
            "input_tokens": int(r.input_tokens or 0),
            "output_tokens": int(r.output_tokens or 0),
            "last_call_at": r.last_call_at.isoformat() if r.last_call_at else None,
        }
        for r in await db.execute(stmt)
    ]
