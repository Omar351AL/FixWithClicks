"""Authentication: login, refresh-token rotation, logout, password changes, user creation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.services import AppServices
from app.audit.service import record_audit
from app.authentication.models import RefreshToken, User
from app.authorization.roles import Role
from app.core.errors import AuthenticationError, ConflictError, RateLimitedError, ValidationFailedError
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    create_access_token,
    hash_password,
    hash_token,
    new_refresh_token,
    password_needs_rehash,
    validate_password_strength,
    verify_password,
)
from app.core.time import utcnow

_GENERIC_LOGIN_ERROR = "Invalid username or password"


@dataclass(slots=True)
class IssuedTokens:
    access_token: str
    access_expires_at: datetime
    refresh_token: str
    refresh_expires_at: datetime
    user: User

    def to_dict(self) -> dict[str, Any]:
        return {
            "token_type": "bearer",
            "access_token": self.access_token,
            "access_token_expires_at": self.access_expires_at.isoformat(),
            "refresh_token": self.refresh_token,
            "refresh_token_expires_at": self.refresh_expires_at.isoformat(),
            "user": serialize_user(self.user),
        }


def serialize_user(user: User) -> dict[str, Any]:
    return {
        "id": str(user.id),
        "username": user.username,
        "display_name": user.display_name,
        "role": user.role,
        "is_active": user.is_active,
        "preferred_language": user.preferred_language,
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        "created_at": user.created_at.isoformat(),
    }


def normalise_username(username: str) -> str:
    return username.strip().lower()


async def create_user(
    db: AsyncSession, *, username: str, display_name: str, password: str, role: Role
) -> User:
    username = normalise_username(username)
    plain = username.replace(".", "").replace("-", "").replace("_", "")
    if not username or len(username) > 64 or not plain.isalnum():
        raise ValidationFailedError("Username may contain letters, digits, '.', '-' and '_' only")
    problems = validate_password_strength(password)
    if problems:
        raise ValidationFailedError("Password does not meet the policy", details={"problems": problems})
    if await db.scalar(select(User.id).where(User.username == username)):
        raise ConflictError(f"User '{username}' already exists", code="username_taken")
    user = User(
        username=username,
        display_name=display_name.strip() or username,
        password_hash=hash_password(password),
        role=role.value,
        password_changed_at=utcnow(),
    )
    db.add(user)
    await db.flush()
    return user


async def administrator_exists(db: AsyncSession) -> bool:
    return (
        await db.scalar(
            select(User.id).where(User.role == Role.ADMINISTRATOR.value, User.is_active.is_(True)).limit(1)
        )
    ) is not None


async def _issue_tokens(
    db: AsyncSession, services: AppServices, user: User, *, user_agent: str | None, ip: str | None
) -> IssuedTokens:
    access, access_exp = create_access_token(
        services.settings, user_id=user.id, role=user.role, token_version=user.token_version
    )
    refresh = new_refresh_token()
    now = utcnow()
    refresh_exp = now + timedelta(days=services.settings.refresh_token_days)
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(refresh),
            token_version=user.token_version,
            created_at=now,
            expires_at=refresh_exp,
            user_agent=(user_agent or "")[:255] or None,
            ip_address=ip,
        )
    )
    return IssuedTokens(access, access_exp, refresh, refresh_exp, user)


async def login(
    db: AsyncSession,
    services: AppServices,
    *,
    username: str,
    password: str,
    ip: str | None,
    user_agent: str | None,
) -> IssuedTokens:
    username = normalise_username(username)
    limiter = services.login_limiter
    keys = [f"user:{username}", f"ip:{ip}:{username}"]
    if any(limiter.is_limited(k) for k in keys):
        retry = max(limiter.retry_after(k) for k in keys)
        record_audit(db, action="auth.login", outcome="rate_limited", actor_username=username,
                     ip_address=ip)
        await db.commit()
        raise RateLimitedError(
            "Too many failed sign-in attempts. Try again later.", details={"retry_after_seconds": retry}
        )
    user = await db.scalar(select(User).where(User.username == username))
    valid = verify_password(user.password_hash if user else DUMMY_PASSWORD_HASH, password)
    if user is None or not valid or not user.is_active:
        for k in keys:
            limiter.hit(k)
        record_audit(
            db, action="auth.login", outcome="failure", actor_username=username, ip_address=ip,
            details={"reason": "inactive" if user and valid else "invalid_credentials"},
        )
        await db.commit()
        raise AuthenticationError(_GENERIC_LOGIN_ERROR, code="invalid_credentials")
    for k in keys:
        limiter.reset(k)
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    user.last_login_at = utcnow()
    tokens = await _issue_tokens(db, services, user, user_agent=user_agent, ip=ip)
    record_audit(db, action="auth.login", actor=user, ip_address=ip)
    await db.commit()
    return tokens


async def refresh(
    db: AsyncSession, services: AppServices, *, refresh_token: str, ip: str | None, user_agent: str | None
) -> IssuedTokens:
    stored = await db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(refresh_token)))
    if stored is None:
        raise AuthenticationError("Invalid refresh token", code="invalid_token")
    user = await db.get(User, stored.user_id)
    now = utcnow()
    if stored.revoked_at is not None:
        if stored.replaced_by_id is None:
            raise AuthenticationError("Refresh token was revoked; sign in again", code="invalid_token")
        # Reuse of a rotated token: assume theft and revoke every session of the user.
        if user is not None:
            user.token_version += 1
            await revoke_all_refresh_tokens(db, user)
            record_audit(db, action="auth.refresh_token_reuse", outcome="failure", actor=user, ip_address=ip)
            await db.commit()
        raise AuthenticationError("Refresh token was already used; sign in again", code="invalid_token")
    if (
        user is None
        or not user.is_active
        or stored.expires_at <= now
        or stored.token_version != user.token_version
    ):
        raise AuthenticationError("Refresh token expired or revoked", code="invalid_token")
    tokens = await _issue_tokens(db, services, user, user_agent=user_agent, ip=ip)
    await db.flush()
    replacement = await db.scalar(
        select(RefreshToken.id).where(RefreshToken.token_hash == hash_token(tokens.refresh_token))
    )
    stored.revoked_at = now
    stored.replaced_by_id = replacement
    await db.commit()
    return tokens


async def revoke_all_refresh_tokens(db: AsyncSession, user: User) -> None:
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


async def logout(db: AsyncSession, *, refresh_token: str, user: User, ip: str | None) -> None:
    stored = await db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(refresh_token)))
    if stored is not None and stored.user_id == user.id and stored.revoked_at is None:
        stored.revoked_at = utcnow()
    record_audit(db, action="auth.logout", actor=user, ip_address=ip)
    await db.commit()


async def change_password(
    db: AsyncSession, *, user: User, current_password: str, new_password: str, ip: str | None
) -> None:
    if not verify_password(user.password_hash, current_password):
        record_audit(db, action="auth.change_password", outcome="failure", actor=user, ip_address=ip)
        await db.commit()
        raise AuthenticationError("Current password is incorrect", code="invalid_credentials")
    problems = validate_password_strength(new_password)
    if problems:
        raise ValidationFailedError("Password does not meet the policy", details={"problems": problems})
    user.password_hash = hash_password(new_password)
    user.password_changed_at = utcnow()
    user.token_version += 1
    await revoke_all_refresh_tokens(db, user)
    record_audit(db, action="auth.change_password", actor=user, ip_address=ip)
    await db.commit()
