"""Health checks and system status."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app import __version__
from app.ai.model_management.service import get_default_configuration, serialize_configuration
from app.ai.prompts.registry import CURRENT_DIAGNOSTIC_PROMPT
from app.api.services import AppServices, get_db, get_services
from app.authentication.dependencies import get_current_user
from app.authentication.models import User
from app.authorization.roles import Permission, has_permission
from app.sessions.models import DiagnosticSession
from app.sessions.state_machine import TERMINAL

router = APIRouter(tags=["system"])


@router.get("/health")
async def health() -> dict[str, str]:
    """Liveness: the process is up."""
    return {"status": "ok", "version": __version__}


@router.get("/health/ready", response_model=None)
async def ready(db: AsyncSession = Depends(get_db)) -> dict[str, str] | JSONResponse:
    """Readiness: the database is reachable."""
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse({"status": "unavailable", "database": "unreachable"}, status_code=503)
    return {"status": "ok", "database": "ok"}


@router.get("/system/status")
async def system_status(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    services: AppServices = Depends(get_services),
) -> dict[str, Any]:
    default = await get_default_configuration(db)
    scope = select(DiagnosticSession.status, func.count()).group_by(DiagnosticSession.status)
    if not has_permission(user.role, Permission.VIEW_ALL_SESSIONS):
        scope = scope.where(DiagnosticSession.owner_id == user.id)
    counts = {status: int(n) for status, n in (await db.execute(scope)).all()}
    active = sum(n for s, n in counts.items() if s not in {t.value for t in TERMINAL} and s != "CREATED")
    return {
        "version": __version__,
        "environment": services.settings.environment,
        "database": "ok",
        "credential_encryption": "configured" if services.cipher.available else "not_configured",
        "default_model": serialize_configuration(default, admin=False) if default else None,
        "prompt_version": CURRENT_DIAGNOSTIC_PROMPT,
        "sessions_by_status": counts,
        "active_sessions": active,
        "instruments": [
            {"instrument_id": i.instrument_id, "name": i.name, "connection_state": i.connection_state,
             "driver_status": i.driver_status, "source_type": i.source_type}
            for i in services.instruments.list()
        ],
    }
