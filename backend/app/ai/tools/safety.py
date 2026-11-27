"""System-defined safety rules enforced by the tool execution layer.

These checks run in code, before any technician instruction is issued or any
instrument is triggered. They do not depend on the system prompt, and a model cannot
override them.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SafetyRule:
    rule_id: str
    description: str


SAFETY_RULES: dict[str, SafetyRule] = {
    r.rule_id: r
    for r in (
        SafetyRule(
            "circuit_de_energized",
            "Resistance, continuity and diode tests require the technician to have confirmed "
            "that the circuit is disconnected from power.",
        ),
        SafetyRule(
            "rework_requires_de_energized",
            "Lifting pins, restoring pins and replacing components require a de-energised board.",
        ),
        SafetyRule(
            "instrument_capability",
            "The session's instrument must declare the requested measurement function.",
        ),
        SafetyRule(
            "instrument_connected",
            "The session's instrument must be connected before a reading is requested.",
        ),
        SafetyRule(
            "probe_location_valid",
            "Probe locations must exist on the documented board (simulated boards).",
        ),
        SafetyRule(
            "no_unjustified_repeat",
            "An identical measurement in an unchanged circuit state needs a stated reason.",
        ),
        SafetyRule(
            "technician_confirmation",
            "Every physical action and probe placement is confirmed by the technician.",
        ),
        SafetyRule(
            "diagnosis_before_completion",
            "A session can only be completed after a diagnosis has been submitted.",
        ),
        SafetyRule(
            "low_voltage_only",
            "FixWithClicks guidance is limited to isolated low-voltage circuits; mains and "
            "high-voltage work is out of scope.",
        ),
        SafetyRule(
            "active_stimulus_disabled",
            "Signal injection and other active stimulus tools are disabled until supported "
            "hardware and safety controls exist.",
        ),
    )
}


class PowerState:
    UNKNOWN = "unknown"
    ENERGIZED = "energized"
    DE_ENERGIZED = "de_energized"


def require_de_energized(power_state: str, what: str) -> str | None:
    """Return a rejection message, or ``None`` when allowed."""
    if power_state != PowerState.DE_ENERGIZED:
        return (
            f"{what} requires a de-energised circuit, but the technician has not confirmed that "
            f"power is disconnected (current power state: {power_state}). First call "
            "request_technician_action with action_kind='disconnect_power'."
        )
    return None
