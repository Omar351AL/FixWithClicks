"""Generic board/netlist description used by simulated boards.

A board is a set of components; each component pin is attached to a named net. Probe
locations (``ProbePoint``) are resolved to electrical nodes. When a technician isolates
(lifts) a pin, that pin is detached from its net and becomes its own node
``ISO:<designator>.<pin>``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from fwc_instruments import ProbeLocationError, ProbePoint


@dataclass(frozen=True, slots=True)
class PinDef:
    pin: str
    name: str
    net: str


@dataclass(frozen=True, slots=True)
class ComponentDef:
    designator: str
    part: str
    description: str
    pins: tuple[PinDef, ...]
    part_number: str | None = None

    def pin(self, pin_id: str) -> PinDef | None:
        for p in self.pins:
            if p.pin.upper() == pin_id.upper():
                return p
        return None


@dataclass(frozen=True, slots=True)
class BoardDefinition:
    board_id: str
    name: str
    summary: str
    functional_description: tuple[str, ...]
    components: tuple[ComponentDef, ...]
    net_descriptions: dict[str, str] = field(default_factory=dict)
    disclaimer: str = ""

    def component(self, designator: str) -> ComponentDef | None:
        for c in self.components:
            if c.designator.upper() == designator.upper():
                return c
        return None

    def pin_ref(self, probe: ProbePoint) -> tuple[ComponentDef, PinDef]:
        """Resolve a probe point to a concrete component pin.

        Single-pin components (test points) may be referenced without a pin.
        """
        comp = self.component(probe.designator)
        if comp is None:
            raise ProbeLocationError(
                f"Component {probe.designator.upper()} does not exist on board {self.board_id}"
            )
        if probe.pin is None:
            if len(comp.pins) == 1:
                return comp, comp.pins[0]
            raise ProbeLocationError(
                f"{comp.designator} has {len(comp.pins)} pins; specify which pin to probe"
            )
        pin = comp.pin(probe.pin)
        if pin is None:
            valid = ", ".join(p.pin for p in comp.pins)
            raise ProbeLocationError(
                f"{comp.designator} has no pin {probe.pin!r}. Valid pins: {valid}"
            )
        return comp, pin

    def node_for(self, probe: ProbePoint, isolated_pins: frozenset[str]) -> str:
        comp, pin = self.pin_ref(probe)
        ref = f"{comp.designator}.{pin.pin}"
        if ref in isolated_pins:
            return f"ISO:{ref}"
        return pin.net

    def pin_node(self, ref: str, isolated_pins: frozenset[str]) -> str:
        """Node of a pin given as ``U1.16``."""
        designator, _, pin_id = ref.partition(".")
        return self.node_for(ProbePoint(designator, pin_id or None), isolated_pins)

    def public_documentation(self) -> dict[str, Any]:
        """Board documentation equivalent to a schematic. Safe to share with AI models."""
        return {
            "board_id": self.board_id,
            "name": self.name,
            "summary": self.summary,
            "functional_description": list(self.functional_description),
            "components": [
                {
                    "designator": c.designator,
                    "part": c.part,
                    "part_number": c.part_number,
                    "description": c.description,
                    "pins": [{"pin": p.pin, "name": p.name, "net": p.net} for p in c.pins],
                }
                for c in self.components
            ],
            "nets": dict(self.net_descriptions),
            "disclaimer": self.disclaimer,
        }
