"""Read-mostly catalog endpoints: instruments, simulator scenarios, components, tools, reports."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.tools.safety import SAFETY_RULES
from app.api.services import AppServices, client_ip, get_db, get_services
from app.audit.service import record_audit
from app.authentication.dependencies import get_current_user, require_permission
from app.authentication.models import User
from app.authorization.roles import Permission, has_permission
from app.core.errors import NotFoundError, ValidationFailedError
from app.reports.models import DiagnosticReport
from app.sessions.models import DiagnosticSession
from fwc_simulator import RB4_BOARD, list_scenarios

router = APIRouter(tags=["catalog"])


@router.get("/instruments")
async def list_instruments(
    _: User = Depends(get_current_user), services: AppServices = Depends(get_services)
) -> list[dict[str, Any]]:
    return [i.to_dict() for i in services.instruments.list()]


@router.get("/instruments/{instrument_id}")
async def get_instrument(
    instrument_id: str, _: User = Depends(get_current_user), services: AppServices = Depends(get_services)
) -> dict[str, Any]:
    descriptor = services.instruments.get(instrument_id)
    if descriptor is None:
        raise NotFoundError("Instrument not found")
    return descriptor.to_dict()


async def _set_connection(instrument_id: str, connected: bool, request: Request, user: User,
                          db: AsyncSession, services: AppServices) -> dict[str, Any]:
    try:
        descriptor = services.instruments.set_connected(instrument_id, connected)
    except ValueError as exc:
        raise ValidationFailedError(str(exc)) from exc
    record_audit(db, action="instrument.connect" if connected else "instrument.disconnect",
                 actor=user, target_type="instrument", target_id=instrument_id,
                 ip_address=client_ip(request))
    await db.commit()
    return descriptor.to_dict()


@router.post("/instruments/{instrument_id}/connect")
async def connect_instrument(
    instrument_id: str, request: Request,
    user: User = Depends(require_permission(Permission.MANAGE_INSTRUMENTS)),
    db: AsyncSession = Depends(get_db), services: AppServices = Depends(get_services),
) -> dict[str, Any]:
    return await _set_connection(instrument_id, True, request, user, db, services)


@router.post("/instruments/{instrument_id}/disconnect")
async def disconnect_instrument(
    instrument_id: str, request: Request,
    user: User = Depends(require_permission(Permission.MANAGE_INSTRUMENTS)),
    db: AsyncSession = Depends(get_db), services: AppServices = Depends(get_services),
) -> dict[str, Any]:
    return await _set_connection(instrument_id, False, request, user, db, services)


@router.get("/simulator/scenarios")
async def scenarios(_: User = Depends(get_current_user)) -> list[dict[str, Any]]:
    """Public scenario information only. Fault definitions are never returned."""
    return [s.public_view() for s in list_scenarios()]


@router.get("/simulator/boards/{board_id}")
async def board_documentation(board_id: str, _: User = Depends(get_current_user)) -> dict[str, Any]:
    if board_id != RB4_BOARD.board_id:
        raise NotFoundError("Board not found")
    return RB4_BOARD.public_documentation()


@router.get("/components")
async def list_components(
    _: User = Depends(get_current_user),
    services: AppServices = Depends(get_services),
    q: str = Query(default="", max_length=80),
) -> list[dict[str, Any]]:
    return [
        {"id": c["id"], "part_number": c["part_number"], "manufacturer": c["manufacturer"],
         "category": c["category"], "description": c["description"],
         "verification_status": c["verification_status"]}
        for c in services.components.search(q)
    ]


@router.get("/components/{component_id}")
async def get_component(
    component_id: str, _: User = Depends(get_current_user), services: AppServices = Depends(get_services)
) -> dict[str, Any]:
    record = services.components.get(component_id)
    if record is None:
        raise NotFoundError("Component not found")
    return record


@router.get("/tools")
async def list_tools(
    _: User = Depends(get_current_user), services: AppServices = Depends(get_services)
) -> dict[str, Any]:
    return {
        "tools": [t.describe() for t in services.tools.all()],
        "safety_rules": [{"rule_id": r.rule_id, "description": r.description}
                         for r in SAFETY_RULES.values()],
    }


@router.get("/reports")
async def list_reports(
    user: User = Depends(require_permission(Permission.OPERATE_SESSIONS)),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(default=100, ge=1, le=500),
) -> list[dict[str, Any]]:
    latest = (
        select(DiagnosticReport.session_id, func.max(DiagnosticReport.version).label("version"))
        .group_by(DiagnosticReport.session_id).subquery()
    )
    stmt = (
        select(DiagnosticReport, DiagnosticSession)
        .join(latest, (latest.c.session_id == DiagnosticReport.session_id)
              & (latest.c.version == DiagnosticReport.version))
        .join(DiagnosticSession, DiagnosticSession.id == DiagnosticReport.session_id)
        .order_by(DiagnosticReport.generated_at.desc())
        .limit(limit)
    )
    if not has_permission(user.role, Permission.VIEW_ALL_SESSIONS):
        stmt = stmt.where(DiagnosticSession.owner_id == user.id)
    out = []
    for report, session in (await db.execute(stmt)).all():
        diagnosis = report.content.get("diagnosis") or {}
        out.append({
            "report_id": str(report.id),
            "session_id": str(session.id),
            "version": report.version,
            "generated_at": report.generated_at.isoformat(),
            "title": session.title,
            "device_name": session.device_name,
            "status": session.status,
            "outcome": diagnosis.get("outcome"),
            "summary": diagnosis.get("summary"),
            "contains_simulated_data": report.content.get("instruments", {}).get(
                "contains_simulated_data", False),
        })
    return out
