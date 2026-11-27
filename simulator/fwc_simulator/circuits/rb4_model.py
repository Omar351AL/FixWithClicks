"""Electrical behaviour model of the FWC-RB4 board.

The model is behavioural for the energised board (node voltages derived from the
documented circuit and the active faults) and uses linear nodal analysis for ohmmeter
readings on the de-energised board. Documented simplifications (see docs/SIMULATOR.md):

* 74HC08 outputs are modelled low when VCC is below its 2 V operating minimum; back-
  powering through input protection diodes is not modelled.
* ULN2003A Vce(sat) is approximated as 0.62 V + 4 ohm x Ic (about 0.74 V at the 30 mA
  coil current) - a simulator approximation, not a datasheet value.
* U2 output-to-ground resistance on the unpowered board is approximated as 5 kOhm.
* Pin isolation (lifting a pin) changes resistance readings for every pin and changes
  energised voltages for the U1 outputs, U3 outputs, relay coils, OUT-net capacitors,
  F1, U2 and R5.
* Electrolytic capacitor charging during resistance measurement is not modelled.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from fwc_instruments import ProbePoint
from fwc_simulator.circuits.rb4 import GATE_OUTPUT_PIN, RB4_BOARD, ULN_OUTPUT_PIN
from fwc_simulator.circuits.resistive_network import Element, resistance_between
from fwc_simulator.scenarios.model import Scenario
from fwc_simulator.state import PhysicalState

#: Ohmmeter test current used for diode-test approximations (1 mA).
DIODE_TEST_CURRENT_A = 0.001
#: Open-circuit voltage limit of the simulated diode test.
DIODE_TEST_LIMIT_V = 2.8
#: HC logic minimum supply voltage.
HC_VCC_MIN = 2.0
#: Coil voltage at which the simulated relay picks up (70 % of nominal 12 V).
RELAY_PICKUP_V = 8.4
#: Minimum ULN2003A input voltage for the simulator to treat a channel as driven.
ULN_INPUT_ON_V = 1.8


@dataclass(frozen=True, slots=True)
class _EffectiveFaults:
    fuse_open: bool
    regulator_v: float | None
    gate_stuck: frozenset[int]
    channel_open: frozenset[int]
    coil_open: frozenset[int]
    shorted: dict[str, float]
    control_missing: frozenset[int]


class RB4Simulation:
    """Stateless evaluation of one scenario in one physical state."""

    board = RB4_BOARD

    def __init__(self, scenario: Scenario, state: PhysicalState) -> None:
        if scenario.board_id != self.board.board_id:
            raise ValueError(f"Scenario {scenario.scenario_id} is not for {self.board.board_id}")
        self.scenario = scenario
        self.state = state
        replaced = state.replaced_components
        f = scenario.faults
        self.faults = _EffectiveFaults(
            fuse_open=f.fuse_open and "F1" not in replaced,
            regulator_v=f.regulator_output_volts if "U2" not in replaced else None,
            gate_stuck=f.gate_output_stuck_low if "U3" not in replaced else frozenset(),
            channel_open=f.driver_channel_open if "U1" not in replaced else frozenset(),
            coil_open=frozenset(n for n in f.relay_coil_open if f"K{n}" not in replaced),
            shorted={d: r for d, r in f.shorted_capacitors if d not in replaced},
            control_missing=f.control_signal_missing,
        )
        # Component tolerances are fixed per scenario so repeated readings agree.
        rng = random.Random(scenario.seed)
        self.coil_ohms = {n: 400.0 * (1.0 + rng.uniform(-0.05, 0.05)) for n in range(1, 5)}
        self.resistor_ohms = {
            **{f"R{n}": 10_000.0 * (1.0 + rng.uniform(-0.01, 0.01)) for n in range(1, 6)},
            "R9": 4_700.0 * (1.0 + rng.uniform(-0.01, 0.01)),
        }
        self._voltages: dict[str, float] | None = None

    # ------------------------------------------------------------------ helpers
    def _connected(self, ref: str) -> bool:
        return ref not in self.state.isolated_pins

    def _node(self, ref: str) -> str:
        return self.board.pin_node(ref, self.state.isolated_pins)

    def node_for(self, probe: ProbePoint) -> str:
        return self.board.node_for(probe, self.state.isolated_pins)

    # ------------------------------------------------------------------ energised
    def node_voltages(self) -> dict[str, float]:
        if self._voltages is None:
            self._voltages = self._compute_voltages()
        return self._voltages

    def _compute_voltages(self) -> dict[str, float]:
        v: dict[str, float] = {"GND": 0.0}
        if not self.state.powered:
            return v
        f = self.faults
        supply = self.scenario.supply_volts
        v["VIN"] = supply
        fuse_path = self._connected("F1.1") and self._connected("F1.2") and not f.fuse_open
        v12 = supply - 0.02 if fuse_path else 0.0
        v["V12"] = v12

        u2_ok = all(self._connected(f"U2.{p}") for p in ("1", "2", "3"))
        if not u2_ok or v12 < 1.0:
            v5 = 0.0
        elif f.regulator_v is not None:
            v5 = min(f.regulator_v, v12)
        else:
            v5 = min(5.02, max(0.0, v12 - 2.0))
        v["V5"] = v5

        en = v5 if (self._connected("R5.1") and self._connected("R5.2")) else 0.0
        v["EN"] = en

        commands = self.scenario.controller_commands
        for n in range(1, 5):
            v[f"CTRL{n}"] = 4.95 if commands.get(n) and n not in f.control_missing else 0.0

        gate_powered = self._connected("U3.14") and self._connected("U3.7") and v5 >= HC_VCC_MIN
        for n in range(1, 5):
            if not gate_powered:
                drv = 0.0
            elif n in f.gate_stuck:
                drv = 0.08
            else:
                high = v[f"CTRL{n}"] >= 0.7 * v5 and en >= 0.7 * v5
                drv = v5 - 0.06 if high else 0.02
            gate_pin = f"U3.{GATE_OUTPUT_PIN[n]}"
            if self._connected(gate_pin):
                v[f"DRV{n}"] = drv
            else:
                v[f"DRV{n}"] = 0.0
                v[f"ISO:{gate_pin}"] = drv

        uln_ground = self._connected("U1.8")
        for n in range(1, 5):
            out_pin = f"U1.{ULN_OUTPUT_PIN[n]}"
            drive = v[f"DRV{n}"] if self._connected(f"U1.{n}") else 0.0
            channel_on = uln_ground and drive >= ULN_INPUT_ON_V and n not in f.channel_open
            sink_connected = self._connected(out_pin)
            coil_intact = n not in f.coil_open
            coil_ok = coil_intact and self._connected(f"K{n}.A1") and self._connected(f"K{n}.A2")
            cap = f"C{n + 6}"
            short_r = (
                f.shorted.get(cap)
                if self._connected(f"{cap}.1") and self._connected(f"{cap}.2")
                else None
            )
            pull_up = coil_ok and v12 > 0.0
            rc = self.coil_ohms[n]
            if short_r is not None:
                v_out = v12 * short_r / (rc + short_r) if pull_up else 0.0
            elif channel_on and sink_connected:
                v_out = (0.62 + 4.0 * (v12 / rc)) if pull_up else 0.02
            elif pull_up:
                v_out = v12
            else:
                v_out = 0.05  # floating node seen through the meter's input resistance
            v[f"OUT{n}"] = v_out
            if not sink_connected:
                v[f"ISO:{out_pin}"] = 0.0
            if not self._connected(f"K{n}.A2"):
                attached = coil_intact and self._connected(f"K{n}.A1")
                v[f"ISO:K{n}.A2"] = v12 if attached else 0.0
        return v

    def voltage_between(self, positive: str, negative: str) -> float:
        volts = self.node_voltages()
        return volts.get(positive, 0.0) - volts.get(negative, 0.0)

    def relay_energised(self, channel: int) -> bool:
        if not self.state.powered or channel in self.faults.coil_open:
            return False
        if not (self._connected(f"K{channel}.A1") and self._connected(f"K{channel}.A2")):
            return False
        volts = self.node_voltages()
        return volts.get("V12", 0.0) - volts.get(f"OUT{channel}", 0.0) >= RELAY_PICKUP_V

    # ------------------------------------------------------------------ de-energised
    def resistance_elements(self) -> list[Element]:
        f = self.faults
        els: list[Element] = []

        def add(a: str, b: str, ohms: float) -> None:
            els.append((self._node(a), self._node(b), ohms))

        if not f.fuse_open:
            add("F1.1", "F1.2", 0.05)
        for name, ohms in self.resistor_ohms.items():
            add(f"{name}.1", f"{name}.2", ohms)
        add("U2.3", "U2.2", 5_000.0)
        for n in range(1, 5):
            if n not in f.coil_open:
                add(f"K{n}.A1", f"K{n}.A2", self.coil_ohms[n])
            add(f"K{n}.COM", f"K{n}.NC", 0.05)
        for cap, ohms in f.shorted.items():
            add(f"{cap}.1", f"{cap}.2", ohms)
        return els

    def resistance(self, a: str, b: str) -> float | None:
        return resistance_between(self.resistance_elements(), a, b)

    def _junctions(self) -> list[tuple[str, str, float]]:
        juncs: list[tuple[str, str, float]] = []
        for pin in ("10", "11", "12", "13", "14", "15", "16"):
            juncs.append((self._node(f"U1.{pin}"), self._node("U1.9"), 0.66))
            juncs.append((self._node("U1.8"), self._node(f"U1.{pin}"), 0.71))
        for pin in ("1", "2", "3", "4", "5", "6", "8", "9", "10", "11", "12", "13"):
            juncs.append((self._node("U3.7"), self._node(f"U3.{pin}"), 0.58))
            juncs.append((self._node(f"U3.{pin}"), self._node("U3.14"), 0.58))
        return juncs

    def diode_reading(self, anode: str, cathode: str) -> float | None:
        """Approximate diode-test voltage with red on ``anode`` and black on ``cathode``."""
        elements = self.resistance_elements()
        juncs = self._junctions()
        candidates: list[float] = []

        def res(a: str, b: str) -> float | None:
            return resistance_between(elements, a, b)

        direct = res(anode, cathode)
        if direct is not None:
            candidates.append(direct * DIODE_TEST_CURRENT_A)
        for a1, c1, vf1 in juncs:
            if a1 == anode or (r_in := res(anode, a1)) is not None:
                drop_in = 0.0 if a1 == anode else (r_in or 0.0) * DIODE_TEST_CURRENT_A
                if c1 == cathode:
                    candidates.append(drop_in + vf1)
                    continue
                r_out = res(c1, cathode)
                if r_out is not None:
                    candidates.append(drop_in + vf1 + r_out * DIODE_TEST_CURRENT_A)
                for a2, c2, vf2 in juncs:
                    if a2 == c1 and c2 == cathode:
                        candidates.append(drop_in + vf1 + vf2)
        if not candidates:
            return None
        best = min(candidates)
        return best if best <= DIODE_TEST_LIMIT_V else None
