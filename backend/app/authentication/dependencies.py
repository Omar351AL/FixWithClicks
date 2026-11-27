"""Request authentication and permission dependencies."""

from __future__ import annotations

from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.services import AppServices, get_db, get_services
from app.authentication.models import User
from app.authorization.roles import Permission, has_permission
from app.core.errors import AuthenticationError, PermissionDeniedError
from app.core.security import decode_access_token

_bearer = HTTPBearer(auto_error=False)


async def authenticate_token(db: AsyncSession, services: AppServices, token: str) -> User:
    claims = decode_access_token(services.settings, token)
    if claims is None:
        raise AuthenticationError("Invalid or expired access token", code="invalid_token")
    user = await db.get(User, claims.user_id)
    if user is None or not user.is_active or user.token_version != claims.token_version:
        raise AuthenticationError("Access token is no longer valid", code="invalid_token")
    if user.role != claims.role:
        raise AuthenticationError("Role changed; sign in again", code="invalid_token")
    return user


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
    services: AppServices = Depends(get_services),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Authentication required")
    user = await authenticate_token(db, services, credentials.credentials)
    request.state.user = user
    return user


def require_permission(
    permission: Permission,
) -> Callable[..., Coroutine[Any, Any, User]]:
    async def _dependency(user: User = Depends(get_current_user)) -> User:
        if not has_permission(user.role, permission):
            raise PermissionDeniedError(f"This action requires the '{permission.value}' permission")
        return user

    return _dependency
