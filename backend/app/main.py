"""FastAPI application factory."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.administration.router import router as admin_router
from app.ai.model_management.router import router as models_router
from app.ai.orchestration.runner import SessionRunner
from app.ai.tools.executor import ToolExecutor
from app.ai.tools.registry import get_tool_registry
from app.api.catalog_router import router as catalog_router
from app.api.services import AppServices
from app.api.system_router import router as system_router
from app.authentication.router import router as auth_router
from app.components.library import get_component_library
from app.configuration import Settings, get_settings
from app.core.credentials import CredentialCipher
from app.core.errors import install_exception_handlers
from app.core.logging import configure_logging, register_secret
from app.core.rate_limit import SlidingWindowRateLimiter
from app.database.engine import create_engine, create_session_factory
from app.events.bus import EventBus
from app.events.router import router as ws_router
from app.instruments.service import InstrumentManager
from app.sessions.router import router as sessions_router
from app.sessions.service import recover_interrupted_sessions

logger = logging.getLogger(__name__)


def build_services(settings: Settings) -> AppServices:
    register_secret(settings.jwt_secret.get_secret_value())
    for key in settings.credential_encryption_keys.get_secret_value().split(","):
        register_secret(key.strip())
    engine = create_engine(settings)
    registry = get_tool_registry()
    runner = SessionRunner()
    services = AppServices(
        settings=settings,
        engine=engine,
        session_factory=create_session_factory(engine),
        bus=EventBus(),
        instruments=InstrumentManager(),
        components=get_component_library(),
        tools=registry,
        executor=ToolExecutor(registry),
        cipher=CredentialCipher(settings.credential_encryption_keys.get_secret_value()),
        login_limiter=SlidingWindowRateLimiter(
            settings.login_rate_limit_attempts, settings.login_rate_limit_window_seconds
        ),
        runner=runner,
    )
    runner.bind(services)
    return services


def create_app(settings: Settings | None = None, services: AppServices | None = None) -> FastAPI:
    settings = settings or get_settings()
    if len(settings.jwt_secret.get_secret_value()) < 32:
        raise RuntimeError("FWC_JWT_SECRET must be set to at least 32 random characters")
    configure_logging(settings.log_level, json_output=settings.log_json)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        svc = services or build_services(settings)
        app.state.services = svc
        recovered = await recover_interrupted_sessions(svc)
        if recovered:
            logger.warning("sessions_paused_after_restart", extra={"count": recovered})
        if not svc.cipher.available:
            logger.warning("credential_encryption_not_configured")
        logger.info("startup_complete", extra={"version": __version__,
                                               "environment": settings.environment})
        try:
            yield
        finally:
            await svc.runner.shutdown()
            await svc.engine.dispose()

    app = FastAPI(
        title="FixWithClicks API",
        version=__version__,
        lifespan=lifespan,
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/openapi.json",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    install_exception_handlers(app)

    api = APIRouter(prefix=settings.api_prefix)
    for router in (system_router, auth_router, admin_router, models_router, sessions_router,
                   catalog_router, ws_router):
        api.include_router(router)
    app.include_router(api)
    return app
