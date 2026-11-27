from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.services import AppServices, client_ip, get_db, get_services
from app.authentication import service
from app.authentication.dependencies import get_current_user
from app.authentication.models import User

router = APIRouter(tags=["authentication"])


class LoginBody(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class RefreshBody(BaseModel):
    refresh_token: str = Field(min_length=20, max_length=200)


class ChangePasswordBody(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)


class PreferencesBody(BaseModel):
    preferred_language: Literal["en", "ar"]


@router.get("/setup/status")
async def setup_status(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Public: tells the desktop whether the administrator bootstrap has been run."""
    exists = await service.administrator_exists(db)
    return {
        "administrator_exists": exists,
        "bootstrap_instructions": None
        if exists
        else "On the server, run: fwc-admin create-admin --username <name> "
        "(you will be prompted for the password).",
    }


@router.post("/auth/login")
async def login(
    body: LoginBody,
    request: Request,
    db: AsyncSession = Depends(get_db),
    services: AppServices = Depends(get_services),
) -> dict[str, Any]:
    tokens = await service.login(
        db, services, username=body.username, password=body.password,
        ip=client_ip(request), user_agent=request.headers.get("user-agent"),
    )
    return tokens.to_dict()


@router.post("/auth/refresh")
async def refresh(
    body: RefreshBody,
    request: Request,
    db: AsyncSession = Depends(get_db),
    services: AppServices = Depends(get_services),
) -> dict[str, Any]:
    tokens = await service.refresh(
        db, services, refresh_token=body.refresh_token, ip=client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    return tokens.to_dict()


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    body: RefreshBody,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    await service.logout(db, refresh_token=body.refresh_token, user=user, ip=client_ip(request))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/auth/me")
async def me(user: User = Depends(get_current_user)) -> dict[str, Any]:
    return service.serialize_user(user)


@router.patch("/auth/me/preferences")
async def update_preferences(
    body: PreferencesBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    user.preferred_language = body.preferred_language
    await db.commit()
    return service.serialize_user(user)


@router.post("/auth/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    body: ChangePasswordBody,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    await service.change_password(
        db, user=user, current_password=body.current_password,
        new_password=body.new_password, ip=client_ip(request),
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
