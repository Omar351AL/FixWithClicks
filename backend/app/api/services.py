"""Application service container and FastAPI dependencies for it."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import TYPE_CHECKING

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.ai.tools.executor import ToolExecutor
from app.ai.tools.registry import ToolRegistry
from app.components.library import ComponentLibrary
from app.configuration import Settings
from app.core.credentials import CredentialCipher
from app.core.rate_limit import SlidingWindowRateLimiter
from app.events.bus import EventBus
from app.instruments.service import InstrumentManager

if TYPE_CHECKING:
    from app.ai.orchestration.runner import SessionRunner


@dataclass(slots=True)
class AppServices:
    settings: Settings
    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    bus: EventBus
    instruments: InstrumentManager
    components: ComponentLibrary
    tools: ToolRegistry
    executor: ToolExecutor
    cipher: CredentialCipher
    login_limiter: SlidingWindowRateLimiter
    runner: SessionRunner


def get_services(request: Request) -> AppServices:
    services: AppServices = request.app.state.services
    return services


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    services: AppServices = request.app.state.services
    async with services.session_factory() as session:
        yield session


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None
