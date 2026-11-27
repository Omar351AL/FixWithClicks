"""Physical state of a simulated board that technician actions can change.

The state is plain data so the backend can persist it with the diagnostic session and
rebuild the simulation after a restart.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import Any


class PhysicalAction(StrEnum):
    CONNECT_POWER = "connect_power"
    DISCONNECT_POWER = "disconnect_power"
    ISOLATE_PIN = "isolate_pin"
    RESTORE_PIN = "restore_pin"
    REPLACE_COMPONENT = "replace_component"


@dataclass(frozen=True, slots=True)
class PhysicalState:
    powered: bool = True
    isolated_pins: frozenset[str] = field(default_factory=frozenset)
    replaced_components: frozenset[str] = field(default_factory=frozenset)

    def apply(self, action: PhysicalAction, target: str | None = None) -> PhysicalState:
        """Return the state after a technician performs ``action``.

        ``target`` is ``U1.16`` for pin actions or ``C7`` for component replacement.
        """
        if action is PhysicalAction.CONNECT_POWER:
            return replace(self, powered=True)
        if action is PhysicalAction.DISCONNECT_POWER:
            return replace(self, powered=False)
        if not target:
            raise ValueError(f"Action {action.value} requires a target")
        target = target.upper()
        if action is PhysicalAction.ISOLATE_PIN:
            return replace(self, isolated_pins=self.isolated_pins | {target})
        if action is PhysicalAction.RESTORE_PIN:
            return replace(self, isolated_pins=self.isolated_pins - {target})
        if action is PhysicalAction.REPLACE_COMPONENT:
            designator = target.split(".")[0]
            restored = frozenset(p for p in self.isolated_pins if not p.startswith(designator + "."))
            return replace(
                self,
                replaced_components=self.replaced_components | {designator},
                isolated_pins=restored,
            )
        raise ValueError(f"Unknown action {action}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "powered": self.powered,
            "isolated_pins": sorted(self.isolated_pins),
            "replaced_components": sorted(self.replaced_components),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None, *, default_powered: bool = True) -> PhysicalState:
        if not data:
            return cls(powered=default_powered)
        return cls(
            powered=bool(data.get("powered", default_powered)),
            isolated_pins=frozenset(str(p).upper() for p in data.get("isolated_pins", [])),
            replaced_components=frozenset(
                str(c).upper() for c in data.get("replaced_components", [])
            ),
        )
