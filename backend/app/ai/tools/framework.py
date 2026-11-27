"""Tool definition contract, execution context and outcome types.

A tool runs in up to two phases:

1. ``start`` validates and either completes immediately, is rejected, or asks the
   technician for something (probe placement, an action, a typed reading).
2. ``resume`` runs after the technician answers that request, e.g. to acquire the
   reading once probes are confirmed in place.

Handlers never change the session status themselves; the orchestrator applies the
state transitions implied by the returned outcome.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.tools.schema_utils import model_parameters_schema
from app.components.library import ComponentLibrary
from app.diagnostics.models import TechnicianRequest
from app.instruments.service import InstrumentManager
from app.sessions.models import DiagnosticSession, ToolInvocation
from app.sessions.timeline import SessionTimeline


class ToolCategory(StrEnum):
    MEASUREMENT = "electrical_measurement"
    SIGNAL = "signal_and_functional_test"
    INFORMATION = "diagnostic_information"
    TECHNICIAN = "technician_coordination"
    WORKFLOW = "diagnostic_workflow"
    EMBEDDED = "embedded_systems"


class ToolAvailability(StrEnum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"


@dataclass(slots=True)
class ToolContext:
    db: AsyncSession
    session: DiagnosticSession
    timeline: SessionTimeline
    instruments: InstrumentManager
    components: ComponentLibrary


@dataclass(slots=True)
class Completed:
    result: dict[str, Any]
    #: True when the session should move to technician review (complete_session).
    terminal: bool = False


@dataclass(slots=True)
class Rejected:
    reason: str
    rule: str | None = None


@dataclass(slots=True)
class NeedsTechnician:
    kind: str
    title: str
    instruction: str
    details: dict[str, Any] = field(default_factory=dict)
    #: WAITING_FOR_TECHNICIAN or WAITING_FOR_MEASUREMENT
    waiting_status: str = "WAITING_FOR_TECHNICIAN"


ToolOutcome = Completed | Rejected | NeedsTechnician


class ToolHandler(ABC):
    @abstractmethod
    async def start(self, ctx: ToolContext, inv: ToolInvocation, args: Any) -> ToolOutcome: ...

    async def resume(
        self, ctx: ToolContext, inv: ToolInvocation, args: Any, request: TechnicianRequest
    ) -> ToolOutcome:
        raise NotImplementedError(f"{type(self).__name__} has no technician phase")


@dataclass(frozen=True, slots=True)
class ToolDefinition:
    name: str
    category: ToolCategory
    description: str
    input_model: type[BaseModel] | None
    output_description: str
    required_capabilities: tuple[str, ...] = ()
    allowed_roles: frozenset[str] = frozenset({"administrator", "technician"})
    safety_prerequisites: tuple[str, ...] = ()
    timeout_seconds: float = 30.0
    timeout_behavior: str = "The invocation fails and the model receives an error result."
    error_handling: str = "Validation and safety failures are returned to the model as rejections."
    audit: bool = True
    availability: ToolAvailability = ToolAvailability.AVAILABLE
    unavailable_reason: str | None = None
    handler: ToolHandler | None = None

    def parameters_schema(self) -> dict[str, Any]:
        return model_parameters_schema(self.input_model)

    def describe(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "category": self.category.value,
            "description": self.description,
            "input_schema": self.parameters_schema(),
            "output_description": self.output_description,
            "required_capabilities": list(self.required_capabilities),
            "allowed_roles": sorted(self.allowed_roles),
            "safety_prerequisites": list(self.safety_prerequisites),
            "timeout_seconds": self.timeout_seconds,
            "timeout_behavior": self.timeout_behavior,
            "error_handling": self.error_handling,
            "audit": self.audit,
            "availability": self.availability.value,
            "unavailable_reason": self.unavailable_reason,
        }
