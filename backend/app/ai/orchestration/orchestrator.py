"""Diagnostic orchestrator: the single authorised path from model output to effects.

Each step does one unit of work and commits:

1. execute the next pending (or resumed) tool invocation through the ToolExecutor;
2. when every invocation of the current model turn is resolved, send the results back;
3. otherwise call the model (bounded by the session budgets) and record its tool calls.

The session status is changed only through the state machine. Concurrent changes made
by API requests (pause, cancel, technician answers) are detected through the session's
optimistic version column; the orchestrator then re-reads the state instead of
overwriting it.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.exc import StaleDataError

from app.administration.policy import DiagnosticPolicy, get_policy
from app.ai.model_management.models import ModelConfiguration
from app.ai.model_management.service import build_provider, log_provider_call
from app.ai.orchestration.context import build_messages
from app.ai.prompts.registry import load_prompt
from app.ai.providers.base import (
    GenerationRequest,
    GenerationResponse,
    Message,
    MessageRole,
    ProviderError,
    ProviderErrorKind,
    ToolResult,
)
from app.ai.tools.framework import Completed, NeedsTechnician, Rejected, ToolContext
from app.api.services import AppServices
from app.core.time import utcnow
from app.diagnostics.models import TechnicianRequest
from app.reports.builder import generate_report
from app.sessions.models import DiagnosticSession, SessionMessage, ToolInvocation
from app.sessions.state_machine import RUNNABLE, SessionStage, SessionStatus, assert_transition
from app.sessions.timeline import SessionTimeline

logger = logging.getLogger(__name__)

MAX_STEPS_PER_RUN = 500
_MALFORMED_CALL_REASONS = {"MALFORMED_FUNCTION_CALL", "UNEXPECTED_TOOL_CALL"}
MAX_PROVIDER_WAIT_SECONDS = 90.0


def retry_delay(err: ProviderError, attempt: int) -> float:
    """Seconds to wait before retrying after ``err``; ``attempt`` counts from 0.

    Rate limits get a long wait: free tiers allow only a few requests per minute, so
    retrying after a second or two only burns the next request. The provider's own
    hint (Retry-After, Gemini RetryInfo) is used when present.
    """
    backoff = float(min(2**attempt, 8))
    if err.kind is not ProviderErrorKind.QUOTA_OR_RATE_LIMIT:
        return backoff
    if err.retry_after_seconds is not None:
        wait = err.retry_after_seconds + 1.0
    else:
        wait = min(15.0 * 2**attempt, 60.0)
    return min(max(wait, backoff), MAX_PROVIDER_WAIT_SECONDS)


_MALFORMED_NUDGE = (
    "Your previous function call could not be parsed. Call the tool again with arguments that "
    "are valid JSON matching the tool's schema."
)
_NUDGE = (
    "Continue the diagnosis by calling the appropriate tool. If you need information from the "
    "technician use request_board_information or request_confirmation; if you have reached a "
    "conclusion use submit_diagnosis and then complete_session."
)


def append_message(
    db: AsyncSession, session: DiagnosticSession, message: Message, *, model_turn: int | None = None
) -> SessionMessage:
    session.message_sequence += 1
    row = SessionMessage(
        session_id=session.id,
        sequence=session.message_sequence,
        role=message.role.value,
        model_turn=session.model_turns if model_turn is None else model_turn,
        content=message.to_dict(),
    )
    db.add(row)
    return row


def set_status(
    session: DiagnosticSession,
    target: SessionStatus,
    timeline: SessionTimeline | None = None,
    reason: str | None = None,
) -> None:
    if session.status == target.value:
        return
    assert_transition(session.status, target)
    previous = session.status
    session.status = target.value
    session.status_reason = reason
    if timeline is not None and target not in RUNNABLE:
        timeline.record(
            session, "session.status_changed",
            f"Status {previous} -> {target.value}" + (f": {reason}" if reason else ""),
            payload={"from": previous, "to": target.value, "reason": reason},
        )


class DiagnosticOrchestrator:
    def __init__(self, services: AppServices, db: AsyncSession) -> None:
        self.services = services
        self.db = db

    async def advance(self, session_id: uuid.UUID) -> None:
        for _ in range(MAX_STEPS_PER_RUN):
            timeline = SessionTimeline(self.db, self.services.bus)
            try:
                proceed = await self._step(session_id, timeline)
            except StaleDataError:
                await self.db.rollback()
                timeline.discard()
                logger.info("orchestrator_concurrent_update", extra={"session_id": str(session_id)})
                continue
            if not proceed:
                return
        logger.warning("orchestrator_step_limit", extra={"session_id": str(session_id)})

    async def _commit(self, timeline: SessionTimeline) -> None:
        await self.db.commit()
        timeline.publish()

    async def _load(self, session_id: uuid.UUID) -> DiagnosticSession | None:
        return await self.db.get(DiagnosticSession, session_id, populate_existing=True)

    # ------------------------------------------------------------------ main step
    async def _step(self, session_id: uuid.UUID, timeline: SessionTimeline) -> bool:
        session = await self._load(session_id)
        if session is None or SessionStatus(session.status) not in RUNNABLE:
            return False
        inv = await self.db.scalar(
            select(ToolInvocation)
            .where(
                ToolInvocation.session_id == session.id,
                ToolInvocation.status.in_(("pending", "awaiting_resume")),
            )
            .order_by(ToolInvocation.model_turn, ToolInvocation.call_index)
            .limit(1)
        )
        if inv is not None:
            await self._run_invocation(session, inv, timeline)
            await self._commit(timeline)
            return SessionStatus(session.status) in RUNNABLE
        if await self._report_results(session):
            await self._commit(timeline)
            return True
        return await self._model_turn(session, timeline)

    # ------------------------------------------------------------------ tools
    async def _run_invocation(
        self, session: DiagnosticSession, inv: ToolInvocation, timeline: SessionTimeline
    ) -> None:
        set_status(session, SessionStatus.EXECUTING_TOOL)
        ctx = ToolContext(self.db, session, timeline, self.services.instruments, self.services.components)
        outcome = await self.services.executor.run(ctx, inv)
        now = utcnow()
        if isinstance(outcome, Completed):
            inv.status = "completed"
            inv.result = outcome.result
            inv.completed_at = now
            if outcome.terminal:
                await self._finalize(session, inv, timeline)
        elif isinstance(outcome, Rejected):
            inv.status = "rejected"
            inv.error = outcome.reason
            inv.result = {"status": "rejected", "reason": outcome.reason, "rule": outcome.rule}
            inv.completed_at = now
            timeline.record(
                session, "tool.rejected", f"{inv.tool_name} rejected: {outcome.reason}",
                payload={"tool": inv.tool_name, "rule": outcome.rule, "invocation_id": str(inv.id)},
            )
        elif isinstance(outcome, NeedsTechnician):
            request = TechnicianRequest(
                session_id=session.id,
                tool_invocation_id=inv.id,
                kind=outcome.kind,
                title=outcome.title[:200],
                instruction=outcome.instruction,
                details=outcome.details,
            )
            self.db.add(request)
            await self.db.flush()
            inv.status = "waiting_technician"
            inv.technician_request_id = request.id
            set_status(session, SessionStatus(outcome.waiting_status))
            timeline.record(
                session, "technician.request_created", outcome.title,
                actor="system",
                payload={"request_id": str(request.id), "kind": outcome.kind,
                         "tool": inv.tool_name},
            )

    async def _finalize(
        self, session: DiagnosticSession, inv: ToolInvocation, timeline: SessionTimeline
    ) -> None:
        outcome = str(inv.arguments.get("outcome", "inconclusive"))
        target = SessionStatus.COMPLETED if outcome == "completed" else SessionStatus.INCONCLUSIVE
        set_status(session, target, timeline, "Conclusion accepted by the technician")
        session.stage = SessionStage.CLOSED
        session.completed_at = utcnow()
        inv.reported_to_model = True
        await self.db.flush()
        await generate_report(self.db, session, generated_by=None)
        timeline.record(session, "report.generated", "Diagnostic report generated")

    async def _report_results(self, session: DiagnosticSession) -> bool:
        rows = list(
            await self.db.scalars(
                select(ToolInvocation)
                .where(
                    ToolInvocation.session_id == session.id,
                    ToolInvocation.reported_to_model.is_(False),
                    ToolInvocation.status.in_(("completed", "rejected")),
                )
                .order_by(ToolInvocation.model_turn, ToolInvocation.call_index)
            )
        )
        if not rows:
            return False
        results = [
            ToolResult(
                call_id=r.provider_call_id,
                name=r.tool_name,
                content=r.result or {},
                is_error=r.status == "rejected",
            )
            for r in rows
        ]
        append_message(self.db, session, Message(role=MessageRole.TOOL, tool_results=results))
        for r in rows:
            r.reported_to_model = True
        return True

    # ------------------------------------------------------------------ model
    def _budget_problem(self, session: DiagnosticSession, policy: DiagnosticPolicy) -> str | None:
        if session.model_turns >= policy.max_model_turns_per_session:
            return f"Model turn budget reached ({policy.max_model_turns_per_session})."
        if session.tool_calls_count >= policy.max_tool_calls_per_session:
            return f"Tool call budget reached ({policy.max_tool_calls_per_session})."
        used = session.input_tokens + session.output_tokens
        if policy.max_tokens_per_session and used >= policy.max_tokens_per_session:
            return f"Token budget reached ({policy.max_tokens_per_session})."
        return None

    async def _model_turn(self, session: DiagnosticSession, timeline: SessionTimeline) -> bool:
        policy = await get_policy(self.db)
        problem = self._budget_problem(session, policy)
        if problem:
            set_status(session, SessionStatus.PAUSED, timeline,
                       problem + " An administrator can raise the budget; then resume.")
            timeline.record(session, "budget.exhausted", problem)
            await self._commit(timeline)
            return False
        cfg = (
            await self.db.get(ModelConfiguration, session.model_configuration_id)
            if session.model_configuration_id
            else None
        )
        if cfg is None or not cfg.enabled:
            set_status(session, SessionStatus.FAILED, timeline,
                       "The session's model configuration was removed or disabled.")
            session.last_error = session.status_reason
            await self._commit(timeline)
            return False

        set_status(session, SessionStatus.ANALYZING)
        rows = list(
            await self.db.scalars(
                select(SessionMessage)
                .where(SessionMessage.session_id == session.id)
                .order_by(SessionMessage.sequence)
            )
        )
        request = GenerationRequest(
            model=cfg.model_identifier,
            system_prompt=load_prompt(session.prompt_version or "diagnostic-v1"),
            messages=build_messages(rows),
            tools=self.services.tools.specs_for(
                self.services.instruments.functions_for(session.instrument_id)
            ),
            max_output_tokens=cfg.max_output_tokens,
            temperature=cfg.temperature,
            top_p=cfg.top_p,
            timeout_seconds=cfg.timeout_seconds,
        )
        await self._commit(timeline)
        session_id = session.id

        try:
            response, used_cfg = await self._generate(session_id, cfg, request, policy)
        except ProviderError as err:
            session = await self._load(session_id)  # type: ignore[assignment]
            if session is None or session.status != SessionStatus.ANALYZING.value:
                await self._commit(timeline)
                return False
            session.last_error = err.message
            set_status(session, SessionStatus.FAILED, timeline,
                       f"Model provider error ({err.kind.value}): {err.message}")
            timeline.record(session, "model.error", err.message, payload={"kind": err.kind.value})
            await self._commit(timeline)
            return False

        current = await self._load(session_id)
        if current is None or current.status != SessionStatus.ANALYZING.value:
            await self._commit(timeline)  # keep provider call logs; discard the response
            return False
        return await self._apply_response(current, response, used_cfg, policy, timeline)

    async def _generate(
        self,
        session_id: uuid.UUID,
        cfg: ModelConfiguration,
        request: GenerationRequest,
        policy: DiagnosticPolicy,
    ) -> tuple[GenerationResponse, ModelConfiguration]:
        try:
            return await self._call_with_retries(session_id, cfg, request), cfg
        except ProviderError as err:
            # A fallback model has its own quota, so quota errors qualify even when not retryable.
            if not ((err.retryable or err.kind is ProviderErrorKind.QUOTA_OR_RATE_LIMIT)
                    and policy.allow_provider_fallback
                    and policy.fallback_model_configuration_id
                    and policy.fallback_model_configuration_id != cfg.id):
                raise
            fallback = await self.db.get(ModelConfiguration, policy.fallback_model_configuration_id)
            if fallback is None or not fallback.enabled:
                raise
            request.model = fallback.model_identifier
            return await self._call_with_retries(session_id, fallback, request), fallback

    async def _call_with_retries(
        self, session_id: uuid.UUID, cfg: ModelConfiguration, request: GenerationRequest
    ) -> GenerationResponse:
        attempts = cfg.max_retries + 1
        for attempt in range(attempts):
            started = time.monotonic()
            provider = build_provider(
                cfg, self.services.cipher,
                allow_private_endpoints=self.services.settings.allow_private_provider_endpoints,
            )
            try:
                response = await asyncio.wait_for(
                    provider.generate(request), timeout=cfg.timeout_seconds + 5
                )
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                if isinstance(exc, ProviderError):
                    err = exc
                elif isinstance(exc, TimeoutError):
                    err = ProviderError(ProviderErrorKind.TIMEOUT, "Model request timed out")
                else:
                    logger.exception("provider_unexpected_error", extra={"provider": cfg.provider})
                    err = ProviderError(ProviderErrorKind.UNKNOWN,
                                        f"Unexpected provider failure ({type(exc).__name__})")
                log_provider_call(self.db, cfg=cfg, provider=cfg.provider,
                                  model_identifier=cfg.model_identifier, purpose="diagnosis",
                                  started=started, session_id=session_id, error=err)
                if not err.retryable or attempt == attempts - 1:
                    raise err from None
                await asyncio.sleep(retry_delay(err, attempt))
                continue
            finally:
                await provider.aclose()
            log_provider_call(self.db, cfg=cfg, provider=cfg.provider,
                              model_identifier=cfg.model_identifier, purpose="diagnosis",
                              started=started, session_id=session_id, usage=response.usage)
            return response
        raise ProviderError(ProviderErrorKind.UNKNOWN, "No attempts were made")

    async def _apply_response(
        self,
        session: DiagnosticSession,
        response: GenerationResponse,
        cfg: ModelConfiguration,
        policy: DiagnosticPolicy,
        timeline: SessionTimeline,
    ) -> bool:
        session.model_turns += 1
        session.input_tokens += response.usage.input_tokens or 0
        session.output_tokens += response.usage.output_tokens or 0
        session.last_error = None
        append_message(
            self.db, session,
            Message(role=MessageRole.ASSISTANT, text=response.text,
                    tool_calls=response.tool_calls, provider_data=response.provider_data),
        )
        if response.text:
            timeline.record(session, "model.message", response.text[:1500], actor="model",
                            payload={"model": cfg.model_identifier})
        if response.tool_calls:
            session.consecutive_text_turns = 0
            seen: set[str] = set()
            for index, call in enumerate(response.tool_calls):
                call_id = call.call_id if call.call_id not in seen else f"{call.call_id}_{index}"
                seen.add(call_id)
                call.call_id = call_id
                self.db.add(
                    ToolInvocation(
                        session_id=session.id,
                        model_turn=session.model_turns,
                        call_index=index,
                        provider_call_id=call_id,
                        tool_name=call.name[:64],
                        arguments=_safe_arguments(call.arguments),
                        status="pending",
                    )
                )
            session.tool_calls_count += len(response.tool_calls)
            timeline.record(
                session, "model.tool_calls",
                "Model requested: " + ", ".join(c.name for c in response.tool_calls),
                actor="model",
                payload={"tools": [c.name for c in response.tool_calls], "turn": session.model_turns},
            )
            set_status(session, SessionStatus.EXECUTING_TOOL)
        else:
            session.consecutive_text_turns += 1
            malformed = (response.finish_reason or "").upper() in _MALFORMED_CALL_REASONS
            if malformed:
                timeline.record(
                    session, "model.tool_call_malformed",
                    f"The model produced a malformed tool call ({response.finish_reason})",
                    payload={"finish_reason": response.finish_reason},
                )
            if session.consecutive_text_turns >= policy.max_consecutive_text_turns:
                set_status(session, SessionStatus.PAUSED, timeline,
                           "The model stopped using tools. Add a note or resume to continue.")
            else:
                append_message(self.db, session, Message(
                    role=MessageRole.USER, text=_MALFORMED_NUDGE if malformed else _NUDGE))
        await self._commit(timeline)
        return SessionStatus(session.status) in RUNNABLE


def _safe_arguments(arguments: dict[str, Any]) -> dict[str, Any]:
    """Arguments are stored as JSON; anything non-serialisable becomes a string."""
    import json

    try:
        json.dumps(arguments)
        return arguments
    except (TypeError, ValueError):
        return {"_unserialisable": str(arguments)[:2000]}
