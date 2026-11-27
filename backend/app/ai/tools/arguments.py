"""Typed, validated input models for every implemented tool.

Models use ``extra="forbid"`` so unexpected arguments from a model are rejected rather
than silently ignored. Free-text fields have length limits. Identifiers are
pattern-checked; nothing here is ever interpreted as an executable command.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

DESIGNATOR_PATTERN = r"^[A-Za-z]{1,4}[0-9]{0,4}[A-Za-z]?$"
PIN_PATTERN = r"^[A-Za-z0-9_+\-]{1,12}$"
TARGET_PATTERN = r"^[A-Za-z]{1,4}[0-9]{0,4}[A-Za-z]?(\.[A-Za-z0-9_+\-]{1,12})?$"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ProbeArg(_Strict):
    designator: str = Field(
        pattern=DESIGNATOR_PATTERN,
        description="Reference designator of the probed component or test point, e.g. U1, K1, TP1, J2.",
    )
    pin: str | None = Field(
        default=None,
        pattern=PIN_PATTERN,
        description="Pin identifier, e.g. 16 or A1. Omit only for single-pin test points.",
    )
    label: str | None = Field(
        default=None, max_length=40, description="Optional signal name for the technician, e.g. OUT1."
    )


class MeasurementArgs(_Strict):
    positive_probe: ProbeArg = Field(description="Location for the RED (positive) probe.")
    negative_probe: ProbeArg = Field(description="Location for the BLACK (reference) probe.")
    purpose: str = Field(
        min_length=5,
        max_length=300,
        description="Why this measurement is needed. Shown to the technician.",
    )
    repeat_reason: str | None = Field(
        default=None,
        max_length=200,
        description=(
            "Only when repeating an identical measurement with no intervening physical change: "
            "explain why."
        ),
    )


class TechnicianActionKind(StrEnum):
    CONNECT_POWER = "connect_power"
    DISCONNECT_POWER = "disconnect_power"
    ISOLATE_PIN = "isolate_pin"
    RESTORE_PIN = "restore_pin"
    REPLACE_COMPONENT = "replace_component"
    INSPECT = "inspect"
    ADJUST_SETUP = "adjust_setup"
    OTHER = "other"


PIN_ACTIONS = {TechnicianActionKind.ISOLATE_PIN, TechnicianActionKind.RESTORE_PIN}
REWORK_ACTIONS = PIN_ACTIONS | {TechnicianActionKind.REPLACE_COMPONENT}


class TechnicianActionArgs(_Strict):
    action_kind: TechnicianActionKind = Field(description="Category of the physical action.")
    instruction: str = Field(
        min_length=10, max_length=600, description="Precise instruction for the technician."
    )
    target: str | None = Field(
        default=None,
        pattern=TARGET_PATTERN,
        description="Pin (U1.16) for isolate/restore_pin, or component (C7) for replace_component.",
    )
    reason: str = Field(min_length=5, max_length=300, description="Why the action is needed.")

    @model_validator(mode="after")
    def _target_rules(self) -> TechnicianActionArgs:
        if self.action_kind in PIN_ACTIONS and (not self.target or "." not in self.target):
            raise ValueError("isolate_pin/restore_pin require target in the form DESIGNATOR.PIN")
        if self.action_kind is TechnicianActionKind.REPLACE_COMPONENT and not self.target:
            raise ValueError("replace_component requires a target designator")
        return self


class ConfirmationArgs(_Strict):
    question: str = Field(min_length=10, max_length=400, description="Yes/no question.")
    reason: str = Field(min_length=5, max_length=300)


class ComponentMarkingArgs(_Strict):
    designator: str = Field(pattern=DESIGNATOR_PATTERN)
    instruction: str = Field(min_length=5, max_length=400)


class BoardInformationArgs(_Strict):
    question: str = Field(min_length=10, max_length=600)


class PartNumberArgs(_Strict):
    part_number: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9\-_/.]+$")


class HistoryArgs(_Strict):
    limit: int = Field(default=20, ge=1, le=100)


class EvidenceBasis(StrEnum):
    OBSERVED = "observed"
    CONFIRMED_FACT = "confirmed_fact"
    INTERPRETATION = "interpretation"


class ObservationArgs(_Strict):
    statement: str = Field(min_length=5, max_length=500)
    basis: EvidenceBasis = Field(
        description="observed = direct measurement/observation; confirmed_fact = verified by "
        "technician or documentation; interpretation = your inference."
    )
    measurement_ids: list[str] = Field(default_factory=list, max_length=10)


class HypothesisStatus(StrEnum):
    PROPOSED = "proposed"
    SUPPORTED = "supported"
    WEAKENED = "weakened"
    REFUTED = "refuted"
    CONFIRMED = "confirmed"


class Likelihood(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class HypothesisArgs(_Strict):
    key: str = Field(pattern=r"^H[0-9]{1,2}$", description="Stable key such as H1, H2.")
    title: str = Field(min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=800)
    status: HypothesisStatus
    likelihood: Likelihood
    rationale: str = Field(min_length=5, max_length=600)
    evidence_measurement_ids: list[str] = Field(default_factory=list, max_length=20)


class DiagnosisOutcome(StrEnum):
    FAULT_CONFIRMED = "fault_confirmed"
    FAULT_SUSPECTED = "fault_suspected"
    NO_FAULT_FOUND = "no_fault_found"
    INCONCLUSIVE = "inconclusive"


class ComponentStatus(StrEnum):
    CONFIRMED = "confirmed"
    SUSPECTED = "suspected"


class FaultyComponentArg(_Strict):
    designator: str = Field(pattern=DESIGNATOR_PATTERN)
    failure_mode: str = Field(min_length=3, max_length=200)
    status: ComponentStatus


class EvidenceArg(_Strict):
    statement: str = Field(min_length=5, max_length=400)
    basis: EvidenceBasis
    measurement_ids: list[str] = Field(default_factory=list, max_length=10)


class DiagnosisArgs(_Strict):
    outcome: DiagnosisOutcome
    summary: str = Field(min_length=10, max_length=1200)
    root_cause: str | None = Field(default=None, max_length=600)
    confidence: Likelihood
    faulty_components: list[FaultyComponentArg] = Field(default_factory=list, max_length=10)
    supporting_evidence: list[EvidenceArg] = Field(min_length=1, max_length=20)
    alternative_explanations: list[str] = Field(default_factory=list, max_length=10)
    remaining_uncertainties: list[str] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def _consistency(self) -> DiagnosisArgs:
        confirmed = any(c.status is ComponentStatus.CONFIRMED for c in self.faulty_components)
        if self.outcome is DiagnosisOutcome.FAULT_CONFIRMED and not confirmed:
            raise ValueError("fault_confirmed requires at least one confirmed faulty component")
        fault = self.outcome in (DiagnosisOutcome.FAULT_CONFIRMED, DiagnosisOutcome.FAULT_SUSPECTED)
        if fault and not self.root_cause:
            raise ValueError("root_cause is required when a fault is confirmed or suspected")
        return self


class RepairPriority(StrEnum):
    REQUIRED = "required"
    RECOMMENDED = "recommended"
    OPTIONAL = "optional"


class RepairActionArg(_Strict):
    action: str = Field(min_length=5, max_length=300)
    component: str | None = Field(default=None, pattern=DESIGNATOR_PATTERN)
    details: str | None = Field(default=None, max_length=600)
    priority: RepairPriority


class RepairArgs(_Strict):
    actions: list[RepairActionArg] = Field(min_length=1, max_length=10)
    verification_steps: list[str] = Field(default_factory=list, max_length=10)
    safety_notes: str | None = Field(default=None, max_length=600)


class VerificationArgs(_Strict):
    instruction: str = Field(min_length=10, max_length=600)
    checks: list[str] = Field(min_length=1, max_length=10)


class CompletionOutcome(StrEnum):
    COMPLETED = "completed"
    INCONCLUSIVE = "inconclusive"


class CompleteSessionArgs(_Strict):
    outcome: CompletionOutcome
    summary: str = Field(min_length=10, max_length=800)
