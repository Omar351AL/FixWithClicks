"""Roles and permissions. Authorization is enforced in the backend for every endpoint."""

from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    ADMINISTRATOR = "administrator"
    TECHNICIAN = "technician"


class Permission(StrEnum):
    MANAGE_USERS = "manage_users"
    MANAGE_MODELS = "manage_models"
    MANAGE_POLICY = "manage_policy"
    VIEW_AUDIT = "view_audit"
    MANAGE_INSTRUMENTS = "manage_instruments"
    OPERATE_SESSIONS = "operate_sessions"
    VIEW_ALL_SESSIONS = "view_all_sessions"


ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.ADMINISTRATOR: frozenset(Permission),
    Role.TECHNICIAN: frozenset({Permission.OPERATE_SESSIONS}),
}


def has_permission(role: str, permission: Permission) -> bool:
    try:
        return permission in ROLE_PERMISSIONS[Role(role)]
    except ValueError:
        return False
