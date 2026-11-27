"""Shared fixtures.

Database: SQLite (fast, default) or PostgreSQL when ``FWC_TEST_DATABASE_URL`` is set
(CI and local verification). The schema is created from ORM metadata per test; Alembic
migrations are verified separately (``alembic upgrade head`` + ``alembic check``).

No test calls a paid API. The deterministic mock provider drives AI workflows.
"""

from __future__ import annotations

import os
import secrets
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

import httpx
import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import text

from app.api.services import AppServices
from app.authentication.service import create_user
from app.authorization.roles import Role
from app.configuration import Settings
from app.database.models import Base
from app.main import build_services, create_app

ADMIN_PASSWORD = "Admin-Password-2026!"
TECH_PASSWORD = "Technician-Pass-2026!"


def _database_url(tmp_path: Any) -> str:
    url = os.environ.get("FWC_TEST_DATABASE_URL")
    if url:
        return url
    return f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"


@pytest.fixture
def settings(tmp_path: Any) -> Settings:
    return Settings(
        environment="test",
        database_url=_database_url(tmp_path),
        jwt_secret=SecretStr(secrets.token_urlsafe(48)),
        credential_encryption_keys=SecretStr(Fernet.generate_key().decode()),
        log_json=False,
        log_level="WARNING",
        login_rate_limit_attempts=3,
        login_rate_limit_window_seconds=60,
    )


@pytest.fixture
async def services(settings: Settings) -> AsyncIterator[AppServices]:
    svc = build_services(settings)
    async with svc.engine.begin() as conn:
        if svc.engine.dialect.name == "postgresql":
            await conn.execute(text("DROP SCHEMA public CASCADE"))
            await conn.execute(text("CREATE SCHEMA public"))
        await conn.run_sync(Base.metadata.create_all)
    yield svc
    await svc.runner.shutdown()
    await svc.engine.dispose()


@pytest.fixture
async def client(settings: Settings, services: AppServices) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(settings, services)
    app.state.services = services  # ASGITransport does not run the lifespan
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test/api/v1") as c:
        yield c


@dataclass
class Actor:
    user_id: uuid.UUID
    username: str
    headers: dict[str, str]
    refresh_token: str


async def _make_user(services: AppServices, username: str, password: str, role: Role) -> uuid.UUID:
    async with services.session_factory() as db:
        user = await create_user(db, username=username, display_name=username.title(),
                                 password=password, role=role)
        await db.commit()
        return user.id


async def _login(client: httpx.AsyncClient, username: str, password: str) -> dict[str, Any]:
    resp = await client.post("/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.fixture
async def admin(client: httpx.AsyncClient, services: AppServices) -> Actor:
    uid = await _make_user(services, "admin", ADMIN_PASSWORD, Role.ADMINISTRATOR)
    data = await _login(client, "admin", ADMIN_PASSWORD)
    return Actor(uid, "admin", {"Authorization": f"Bearer {data['access_token']}"}, data["refresh_token"])


@pytest.fixture
async def technician(client: httpx.AsyncClient, services: AppServices) -> Actor:
    uid = await _make_user(services, "tech", TECH_PASSWORD, Role.TECHNICIAN)
    data = await _login(client, "tech", TECH_PASSWORD)
    return Actor(uid, "tech", {"Authorization": f"Bearer {data['access_token']}"}, data["refresh_token"])


@pytest.fixture
async def mock_model(client: httpx.AsyncClient, admin: Actor) -> dict[str, Any]:
    resp = await client.post(
        "/admin/model-configurations",
        headers=admin.headers,
        json={"provider": "mock", "display_name": "Mock diagnostician",
              "model_identifier": "fwc-mock-diagnostician-1"},
    )
    assert resp.status_code == 201, resp.text
    data: dict[str, Any] = resp.json()
    assert data["is_default"] is True
    return data
