"""Built-in scenarios for the FWC-RB4 relay driver board.

Titles are symptom-based on purpose: several scenarios share the same symptom, so the
diagnosis must come from measurements, not from the scenario name. Fault definitions
are hidden from models; see ``docs/SIMULATOR.md`` for the documented circuit
assumptions.
"""

from __future__ import annotations

from fwc_simulator.scenarios.model import FaultSpec, Scenario

_NO_CLICK = (
    "Relay K1 never clicks when the controller commands channel 1 ON. "
    "Channels 2-4 were reported to work normally."
)
_NONE_WORK = "None of the four relays operate. The board looks undamaged on visual inspection."

SCENARIOS: tuple[Scenario, ...] = (
    Scenario(
        scenario_id="RB4-S01",
        title="Load on K1 does not operate",
        board_id="FWC-RB4",
        device_name="Irrigation pump controller relay board",
        reported_symptoms=(
            "The pump wired to relay K1 does not run when the controller commands channel 1 "
            "ON. The board was returned from the field for inspection."
        ),
        supply_volts=12.05,
        controller_commands={1: True, 2: False, 3: False, 4: False},
        seed=1101,
        faults=FaultSpec(),
    ),
    Scenario(
        scenario_id="RB4-S02",
        title="K1 never clicks (A)",
        board_id="FWC-RB4",
        device_name="Conveyor interlock relay board",
        reported_symptoms=_NO_CLICK,
        supply_volts=12.02,
        controller_commands={1: True, 2: False, 3: False, 4: False},
        seed=1202,
        faults=FaultSpec(driver_channel_open=frozenset({1})),
    ),
    Scenario(
        scenario_id="RB4-S03",
        title="K1 never clicks (B)",
        board_id="FWC-RB4",
        device_name="HVAC damper relay board",
        reported_symptoms=_NO_CLICK,
        supply_volts=11.98,
        controller_commands={1: True, 2: False, 3: False, 4: False},
        seed=1303,
        faults=FaultSpec(control_signal_missing=frozenset({1})),
    ),
    Scenario(
        scenario_id="RB4-S04",
        title="K1 never clicks (C)",
        board_id="FWC-RB4",
        device_name="Lighting contactor relay board",
        reported_symptoms=_NO_CLICK,
        supply_volts=12.04,
        controller_commands={1: True, 2: False, 3: False, 4: False},
        seed=1404,
        faults=FaultSpec(relay_coil_open=frozenset({1})),
    ),
    Scenario(
        scenario_id="RB4-S05",
        title="No relay operates (A)",
        board_id="FWC-RB4",
        device_name="Greenhouse vent relay board",
        reported_symptoms=_NONE_WORK,
        supply_volts=12.01,
        controller_commands={1: True, 2: False, 3: False, 4: False},
        seed=1505,
        faults=FaultSpec(fuse_open=True),
    ),
    Scenario(
        scenario_id="RB4-S06",
        title="K1 stays energised",
        board_id="FWC-RB4",
        device_name="Pump sequencer relay board",
        reported_symptoms=(
            "Relay K1 stays energised (clicked in) even when the controller commands channel 1 "
            "OFF. The other channels switch normally."
        ),
        supply_volts=12.03,
        controller_commands={1: False, 2: False, 3: False, 4: False},
        seed=1606,
        faults=FaultSpec(shorted_capacitors=(("C7", 0.4),)),
    ),
    Scenario(
        scenario_id="RB4-S07",
        title="No relay operates (B)",
        board_id="FWC-RB4",
        device_name="Gate opener relay board",
        reported_symptoms=_NONE_WORK,
        supply_volts=12.06,
        controller_commands={1: True, 2: False, 3: False, 4: False},
        seed=1707,
        faults=FaultSpec(regulator_output_volts=0.85),
    ),
    Scenario(
        scenario_id="RB4-S08",
        title="K1 never clicks (D)",
        board_id="FWC-RB4",
        device_name="Fountain pump relay board",
        reported_symptoms=_NO_CLICK,
        supply_volts=12.00,
        controller_commands={1: True, 2: False, 3: False, 4: False},
        seed=1808,
        faults=FaultSpec(gate_output_stuck_low=frozenset({1})),
    ),
)

_BY_ID = {s.scenario_id: s for s in SCENARIOS}


def get_scenario(scenario_id: str) -> Scenario:
    try:
        return _BY_ID[scenario_id]
    except KeyError as exc:
        raise KeyError(f"Unknown simulator scenario {scenario_id!r}") from exc


def list_scenarios() -> list[Scenario]:
    return list(SCENARIOS)
