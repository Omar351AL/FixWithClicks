"""In-process background runner: at most one orchestrator task per session.

Limitation (documented): runs inside the API process. Multiple API replicas would need
a distributed lock or a job queue; the optimistic version column on sessions still
prevents conflicting writes.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import uuid
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.api.services import AppServices

logger = logging.getLogger(__name__)


class SessionRunner:
    def __init__(self) -> None:
        self._services: AppServices | None = None
        self._tasks: dict[uuid.UUID, asyncio.Task[None]] = {}
        self._rerun: set[uuid.UUID] = set()

    def bind(self, services: AppServices) -> None:
        self._services = services

    def is_running(self, session_id: uuid.UUID) -> bool:
        task = self._tasks.get(session_id)
        return task is not None and not task.done()

    def schedule(self, session_id: uuid.UUID) -> None:
        if self.is_running(session_id):
            self._rerun.add(session_id)
            return
        self._tasks[session_id] = asyncio.create_task(self._run(session_id), name=f"session-{session_id}")

    async def _run(self, session_id: uuid.UUID) -> None:
        from app.ai.orchestration.orchestrator import DiagnosticOrchestrator

        assert self._services is not None
        try:
            while True:
                self._rerun.discard(session_id)
                async with self._services.session_factory() as db:
                    await DiagnosticOrchestrator(self._services, db).advance(session_id)
                if session_id not in self._rerun:
                    break
        except asyncio.CancelledError:
            logger.info("session_run_cancelled", extra={"session_id": str(session_id)})
            raise
        except Exception as exc:
            logger.exception("session_run_failed", extra={"session_id": str(session_id)})
            await self._mark_failed(session_id, exc)
        finally:
            self._tasks.pop(session_id, None)

    async def _mark_failed(self, session_id: uuid.UUID, exc: Exception) -> None:
        """Never leave a session stuck in a running state after an internal error."""
        from app.ai.orchestration.orchestrator import set_status
        from app.sessions.models import DiagnosticSession
        from app.sessions.state_machine import RUNNABLE, SessionStatus
        from app.sessions.timeline import SessionTimeline

        assert self._services is not None
        try:
            async with self._services.session_factory() as db:
                session = await db.get(DiagnosticSession, session_id)
                if session is None or SessionStatus(session.status) not in RUNNABLE:
                    return
                timeline = SessionTimeline(db, self._services.bus)
                reason = f"Internal error ({type(exc).__name__}). Resume to retry."
                session.last_error = reason
                set_status(session, SessionStatus.FAILED, timeline, reason)
                await db.commit()
                timeline.publish()
        except Exception:
            logger.exception("session_mark_failed_error", extra={"session_id": str(session_id)})

    async def cancel(self, session_id: uuid.UUID) -> None:
        self._rerun.discard(session_id)
        task = self._tasks.get(session_id)
        if task is not None and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task

    async def wait_idle(self, session_id: uuid.UUID, timeout: float = 30.0) -> None:  # noqa: ASYNC109
        """Wait until no task runs for the session (used by tests)."""
        deadline = asyncio.get_running_loop().time() + timeout
        while self.is_running(session_id):
            if asyncio.get_running_loop().time() > deadline:
                raise TimeoutError(f"Session {session_id} still running")
            task = self._tasks.get(session_id)
            if task is not None:
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await asyncio.wait_for(asyncio.shield(task), timeout=timeout)

    async def shutdown(self) -> None:
        for session_id in list(self._tasks):
            await self.cancel(session_id)
