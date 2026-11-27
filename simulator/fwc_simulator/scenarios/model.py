"""Scenario and fault models.

A :class:`Scenario` combines public information (what a customer or technician would
report) with a hidden :class:`FaultSpec`. Only :meth:`Scenario.public_view` may be shown
to AI models or written into model context. Expected diagnostic outcomes for evaluation
live outside the simulator (``tests/diagnostic-evaluation``) so that scenario definitions,
instrument responses and test assertions stay separate.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class FaultSpec:
    """Hidden ground truth for a scenario. Never expose to a model."""

    fuse_open: bool = False
    #: Regulator output voltage when U2 is faulty; ``None`` means healthy.
    regulator_output_volts: float | None = None
    #: 74HC08 gates (1-4) whose output is stuck low.
    gate_output_stuck_low: frozenset[int] = field(default_factory=frozenset)
    #: ULN2003A channels (1-4) whose output transistor is open.
    driver_channel_open: frozenset[int] = field(default_factory=frozenset)
    #: Relays K1-K4 whose coil is open.
    relay_coil_open: frozenset[int] = field(default_factory=frozenset)
    #: Capacitors that are shorted, with their short resistance in ohms.
    shorted_capacitors: tuple[tuple[str, float], ...] = ()
    #: Control channels whose signal never reaches J2 (controller or harness fault).
    control_signal_missing: frozenset[int] = field(default_factory=frozenset)


@dataclass(frozen=True, slots=True)
class Scenario:
    scenario_id: str
    title: str
    board_id: str
    device_name: str
    reported_symptoms: str
    supply_volts: float
    controller_commands: dict[int, bool]
    seed: int
    faults: FaultSpec
    initially_powered: bool = True
    notes_for_technician: str = ""

    def public_view(self) -> dict[str, Any]:
        """Information a technician could legitimately report. Contains no fault data."""
        commanded_on = sorted(ch for ch, on in self.controller_commands.items() if on)
        return {
            "scenario_id": self.scenario_id,
            "title": self.title,
            "board_id": self.board_id,
            "device_name": self.device_name,
            "reported_symptoms": self.reported_symptoms,
            "bench_setup": (
                f"Board connected to a {self.supply_volts:.1f} V bench supply on J1. "
                "External controller connected to J2. Channels currently commanded ON: "
                + (", ".join(f"CH{c}" for c in commanded_on) if commanded_on else "none")
                + "."
            ),
            "notes_for_technician": self.notes_for_technician,
        }
