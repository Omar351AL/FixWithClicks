"""Validated tool execution.

The executor is the only path from a model tool call to any effect. It validates the
tool name and arguments, enforces per-tool timeouts and converts unexpected failures
into rejections. Handlers enforce the safety rules.
"""

from __future__ import annotations

import asyncio
import logging

from pydantic import ValidationError

from app.ai.tools.framework import (
    Rejected,
    ToolAvailability,
    ToolContext,
    ToolOutcome,
)
from app.ai.tools.registry import ToolRegistry
from app.core.time import utcnow
from app.diagnostics.models import TechnicianRequest
from app.sessions.models import ToolInvocation

logger = logging.getLogger(__name__)


def format_validation_error(exc: ValidationError) -> str:
    parts = []
    for err in exc.errors()[:6]:
        loc = ".".join(str(p) for p in err.get("loc", ())) or "arguments"
        parts.append(f"{loc}: {err.get('msg')}")
    return "Invalid arguments - " + "; ".join(parts)


class ToolExecutor:
    def __init__(self, registry: ToolRegistry) -> None:
        self.registry = registry

    async def run(self, ctx: ToolContext, inv: ToolInvocation) -> ToolOutcome:
        definition = self.registry.get(inv.tool_name)
        if definition is None or definition.handler is None:
            return Rejected(f"Unknown tool '{inv.tool_name}'.")
        if definition.availability is not ToolAvailability.AVAILABLE:
            return Rejected(f"Tool '{inv.tool_name}' is unavailable: {definition.unavailable_reason}")
        try:
            args = (
                definition.input_model.model_validate(inv.arguments)
                if definition.input_model is not None
                else None
            )
        except ValidationError as exc:
            return Rejected(format_validation_error(exc))
        if definition.input_model is None and inv.arguments:
            return Rejected(f"Tool '{inv.tool_name}' takes no arguments.")

        try:
            if inv.status == "pending":
                inv.started_at = utcnow()
                return await asyncio.wait_for(
                    definition.handler.start(ctx, inv, args), definition.timeout_seconds
                )
            if inv.status == "awaiting_resume" and inv.technician_request_id is not None:
                request = await ctx.db.get(TechnicianRequest, inv.technician_request_id)
                if request is None:
                    return Rejected("Technician request record is missing.")
                return await asyncio.wait_for(
                    definition.handler.resume(ctx, inv, args, request), definition.timeout_seconds
                )
        except TimeoutError:
            return Rejected(f"Tool '{inv.tool_name}' timed out after {definition.timeout_seconds:.0f} s.")
        except Exception:
            logger.exception("tool_execution_failed", extra={"tool": inv.tool_name})
            return Rejected(f"Tool '{inv.tool_name}' failed with an internal error.")
        return Rejected(f"Invocation is not executable in status {inv.status}.")
