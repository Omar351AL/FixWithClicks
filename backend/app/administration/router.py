"""Administration API: users, diagnostic policy and the audit log."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.administration.policy import DiagnosticPolicy, get_policy, save_policy
from app.ai.model_management.models import ModelConfiguration
from app.api.services import client_ip, get_db
from app.audit.models import AuditEvent
from app.audit.service import record_audit, serialize_audit
from app.authentication import service as auth_service
from app.authentication.dependencies import require_permission
from app.authentication.models import User
from app.authorization.roles import Permission, Role
from app.core.errors import ConflictError, NotFoundError, ValidationFailedError
from app.core.security import hash_password, validate_password_strength

router = APIRouter(prefix="/admin", tags=["administration"])


class CreateUserBody(BaseModel):
    username: str = Field(min_length=2, max_length=64)
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=256)
    role: Role


class UpdateUserBody(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    role: Role | None = None
    is_active: bool | None = None
    new_password: str | None = Field(default=None, max_length=256)


@router.get("/users")
async def list_users(
    _: User = Depends(require_permission(Permission.MANAGE_USERS)), db: AsyncSession = Depends(get_db)
) -> list[dict[str, Any]]:
    users = await db.scalars(select(User).order_by(User.username))
    return [auth_service.serialize_user(u) for u in users]


@router.post("/users", status_code=201)
async def create_user(
    body: CreateUserBody,
    request: Request,
    admin: User = Depends(require_permission(Permission.MANAGE_USERS)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    user = await auth_service.create_user(
        db, username=body.username, display_name=body.display_name, password=body.password, role=body.role
    )
    record_audit(db, action="admin.user_created", actor=admin, target_type="user",
                 target_id=str(user.id), ip_address=client_ip(request),
                 details={"username": user.username, "role": user.role})
    await db.commit()
    return auth_service.serialize_user(user)


async def _active_admin_count(db: AsyncSession) -> int:
    return int(
        await db.scalar(
            select(func.count()).select_from(User).where(
                User.role == Role.ADMINISTRATOR.value, User.is_active.is_(True)
            )
        )
        or 0
    )


@router.patch("/users/{user_id}")
async def update_user(
    user_id: uuid.UUID,
    body: UpdateUserBody,
    request: Request,
    admin: User = Depends(require_permission(Permission.MANAGE_USERS)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    user = await db.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found")
    removing_admin = user.role == Role.ADMINISTRATOR.value and (
        (body.role is not None and body.role is not Role.ADMINISTRATOR) or body.is_active is False
    )
    if removing_admin and await _active_admin_count(db) <= 1:
        raise ConflictError("Cannot remove or demote the last active administrator")
    changes: dict[str, Any] = {}
    if body.display_name is not None:
        user.display_name = body.display_name
        changes["display_name"] = body.display_name
    if body.role is not None and body.role.value != user.role:
        user.role = body.role.value
        user.token_version += 1
        changes["role"] = body.role.value
    if body.is_active is not None and body.is_active != user.is_active:
        user.is_active = body.is_active
        user.token_version += 1
        changes["is_active"] = body.is_active
    if body.new_password:
        problems = validate_password_strength(body.new_password)
        if problems:
            raise ValidationFailedError("Password does not meet the policy", details={"problems": problems})
        user.password_hash = hash_password(body.new_password)
        user.token_version += 1
        changes["password_reset"] = True
    if "role" in changes or "is_active" in changes or "password_reset" in changes:
        await auth_service.revoke_all_refresh_tokens(db, user)
    record_audit(db, action="admin.user_updated", actor=admin, target_type="user",
                 target_id=str(user.id), ip_address=client_ip(request), details=changes)
    await db.commit()
    return auth_service.serialize_user(user)


@router.get("/policy")
async def read_policy(
    _: User = Depends(require_permission(Permission.MANAGE_POLICY)), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    return (await get_policy(db)).model_dump(mode="json")


@router.put("/policy")
async def update_policy(
    body: DiagnosticPolicy,
    request: Request,
    admin: User = Depends(require_permission(Permission.MANAGE_POLICY)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if body.allow_provider_fallback:
        if body.fallback_model_configuration_id is None:
            raise ValidationFailedError("Select a fallback model configuration to enable fallback")
        cfg = await db.get(ModelConfiguration, body.fallback_model_configuration_id)
        if cfg is None or not cfg.enabled:
            raise ValidationFailedError("The fallback model configuration must exist and be enabled")
    await save_policy(db, body, admin.id)
    record_audit(db, action="admin.policy_updated", actor=admin, ip_address=client_ip(request),
                 details=body.model_dump(mode="json"))
    await db.commit()
    return body.model_dump(mode="json")


@router.get("/audit-events")
async def list_audit_events(
    _: User = Depends(require_permission(Permission.VIEW_AUDIT)),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(default=100, ge=1, le=500),
    action: str | None = Query(default=None, max_length=80),
) -> list[dict[str, Any]]:
    stmt = select(AuditEvent).order_by(AuditEvent.occurred_at.desc()).limit(limit)
    if action:
        stmt = stmt.where(AuditEvent.action.startswith(action))
    return [serialize_audit(e) for e in await db.scalars(stmt)]
