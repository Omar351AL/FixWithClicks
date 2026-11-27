"""Physical-consistency tests for the FWC-RB4 scenarios.

These assertions encode the expected electrical behaviour of each scenario. They live
here, separate from the scenario definitions, and are never shown to AI models.
"""

import pytest

from fwc_instruments import MeasurementFunction, MeasurementRequest, ProbePoint, SourceType
from fwc_instruments.base.errors import ProbeLocationError, UnsafeMeasurementError
from fwc_simulator import PhysicalAction, PhysicalState, SimulatedMultimeter, get_scenario
from fwc_simulator.circuits.rb4_model import RB4Simulation
from fwc_simulator.circuits.resistive_network import resistance_between

POWERED = PhysicalState(powered=True)
UNPOWERED = PhysicalState(powered=False)


def p(ref: str) -> ProbePoint:
    d, _, pin = ref.partition(".")
    return ProbePoint(d, pin or None)


def volts(scenario_id: str, pos: str, neg: str = "TP1", state: PhysicalState = POWERED) -> float:
    sim = RB4Simulation(get_scenario(scenario_id), state)
    return sim.voltage_between(sim.node_for(p(pos)), sim.node_for(p(neg)))


def ohms(scenario_id: str, a: str, b: str = "TP1", state: PhysicalState = UNPOWERED) -> float | None:
    sim = RB4Simulation(get_scenario(scenario_id), state)
    return sim.resistance(sim.node_for(p(a)), sim.node_for(p(b)))


def test_network_solver_series_parallel() -> None:
    els = [("a", "b", 100.0), ("b", "c", 100.0), ("a", "c", 200.0)]
    assert resistance_between(els, "a", "c") == pytest.approx(100.0)
    assert resistance_between(els, "a", "z") is None


def test_healthy_board_operates_channel_1() -> None:
    sim = RB4Simulation(get_scenario("RB4-S01"), POWERED)
    assert volts("RB4-S01", "J1.1") == pytest.approx(12.05)
    assert volts("RB4-S01", "TP2") == pytest.approx(12.03, abs=0.01)
    assert volts("RB4-S01", "TP3") == pytest.approx(5.02, abs=0.01)
    assert volts("RB4-S01", "J2.1") == pytest.approx(4.95)
    assert volts("RB4-S01", "U3.3") > 4.5
    assert 0.6 < volts("RB4-S01", "U1.16") < 0.9
    assert volts("RB4-S01", "U1.15") == pytest.approx(12.03, abs=0.01)  # CH2 commanded off
    assert sim.relay_energised(1)
    assert not sim.relay_energised(2)
    coil = ohms("RB4-S01", "K1.A1", "K1.A2")
    assert coil is not None and 370 < coil < 430


def test_s02_driver_channel_open() -> None:
    assert volts("RB4-S02", "U1.1") > 4.5  # input driven
    assert volts("RB4-S02", "U1.16") == pytest.approx(12.0, abs=0.05)  # output not sinking
    assert not RB4Simulation(get_scenario("RB4-S02"), POWERED).relay_energised(1)
    coil = ohms("RB4-S02", "K1.A1", "K1.A2")
    assert coil is not None and 370 < coil < 430
    # Replacing U1 fixes the channel.
    fixed = POWERED.apply(PhysicalAction.REPLACE_COMPONENT, "U1")
    assert RB4Simulation(get_scenario("RB4-S02"), fixed).relay_energised(1)


def test_s03_control_signal_missing() -> None:
    assert volts("RB4-S03", "J2.1") == pytest.approx(0.0)
    assert volts("RB4-S03", "TP3") == pytest.approx(5.02, abs=0.01)
    assert volts("RB4-S03", "U3.2") == pytest.approx(5.02, abs=0.01)  # EN high
    assert volts("RB4-S03", "U3.3") < 0.1
    # Not repairable by replacing board parts.
    fixed = POWERED.apply(PhysicalAction.REPLACE_COMPONENT, "U3")
    assert not RB4Simulation(get_scenario("RB4-S03"), fixed).relay_energised(1)


def test_s04_relay_coil_open() -> None:
    assert volts("RB4-S04", "U1.16") < 0.1  # driver sinking, no coil current
    coil_v = volts("RB4-S04", "K1.A1", "K1.A2")
    assert coil_v > 11.5  # full voltage across coil terminals but no pickup
    assert not RB4Simulation(get_scenario("RB4-S04"), POWERED).relay_energised(1)
    assert ohms("RB4-S04", "K1.A1", "K1.A2") is None  # open coil reads OL


def test_s05_fuse_open() -> None:
    assert volts("RB4-S05", "J1.1") == pytest.approx(12.01)
    assert volts("RB4-S05", "TP2") == pytest.approx(0.0)
    assert volts("RB4-S05", "TP3") == pytest.approx(0.0)
    assert ohms("RB4-S05", "F1.1", "F1.2") is None
    rail = ohms("RB4-S05", "TP2", "TP1")
    assert rail is not None and rail > 1000  # no downstream short


def test_s06_external_short_on_out1() -> None:
    sim = RB4Simulation(get_scenario("RB4-S06"), POWERED)
    assert volts("RB4-S06", "U1.1") < 0.1  # channel commanded off
    assert volts("RB4-S06", "U1.16") < 0.05
    assert sim.relay_energised(1)
    short = ohms("RB4-S06", "U1.16")
    assert short is not None and short < 1.0
    # Lifting U1 pin 16 does not clear the short on the OUT1 net -> external to U1.
    lifted = UNPOWERED.apply(PhysicalAction.ISOLATE_PIN, "U1.16")
    still = ohms("RB4-S06", "K1.A2", "TP1", lifted)
    assert still is not None and still < 1.0
    assert ohms("RB4-S06", "U1.16", "TP1", lifted) is None
    # Lifting C7 clears it.
    c7_lifted = UNPOWERED.apply(PhysicalAction.ISOLATE_PIN, "C7.1")
    cleared = ohms("RB4-S06", "K1.A2", "TP1", c7_lifted)
    assert cleared is not None and cleared > 1000
    c7 = ohms("RB4-S06", "C7.1", "C7.2", c7_lifted)
    assert c7 is not None and c7 < 1.0


def test_s07_regulator_fault() -> None:
    assert volts("RB4-S07", "TP2") == pytest.approx(12.04, abs=0.01)
    assert volts("RB4-S07", "TP3") == pytest.approx(0.85, abs=0.01)
    assert volts("RB4-S07", "U3.3") < 0.1
    load = ohms("RB4-S07", "TP3", "TP1")
    assert load is not None and load > 1000  # 5 V rail not shorted


def test_s08_gate_output_stuck_low() -> None:
    assert volts("RB4-S08", "U3.1") == pytest.approx(4.95)
    assert volts("RB4-S08", "U3.2") == pytest.approx(5.02, abs=0.01)
    assert volts("RB4-S08", "U3.3") < 0.1
    assert volts("RB4-S08", "U3.6") < 0.1  # CH2 commanded off -> low too
    out = ohms("RB4-S08", "U3.3")
    assert out is None or out > 1000  # output not shorted to ground


async def _acquire(scenario: str, fn: MeasurementFunction, a: str, b: str, state: PhysicalState):
    dmm = SimulatedMultimeter(get_scenario(scenario), state)
    return await dmm.acquire(MeasurementRequest(fn, p(a), p(b), sequence=7))


async def test_multimeter_readings_are_labelled_simulated_and_reproducible() -> None:
    r1 = await _acquire("RB4-S01", MeasurementFunction.DC_VOLTAGE, "TP2", "TP1", POWERED)
    r2 = await _acquire("RB4-S01", MeasurementFunction.DC_VOLTAGE, "TP2", "TP1", POWERED)
    assert r1.source_type is SourceType.SIMULATED
    assert r1.display == r2.display
    assert r1.unit == "V"
    assert r1.display.endswith(" V")


async def test_multimeter_refuses_ohms_on_energised_board() -> None:
    with pytest.raises(UnsafeMeasurementError):
        await _acquire("RB4-S01", MeasurementFunction.RESISTANCE, "TP2", "TP1", POWERED)


async def test_multimeter_continuity_and_diode() -> None:
    cont = await _acquire("RB4-S06", MeasurementFunction.CONTINUITY, "U1.16", "TP1", UNPOWERED)
    assert cont.continuity is True
    open_fuse = await _acquire("RB4-S05", MeasurementFunction.CONTINUITY, "F1.1", "F1.2", UNPOWERED)
    assert open_fuse.continuity is False and open_fuse.overload
    # Substrate diode: red on GND, black on an output -> forward drop.
    diode = await _acquire("RB4-S04", MeasurementFunction.DIODE, "TP1", "U1.16", UNPOWERED)
    assert diode.value is not None and 0.5 < diode.value < 0.8
    reverse = await _acquire("RB4-S04", MeasurementFunction.DIODE, "U1.16", "TP1", UNPOWERED)
    assert reverse.overload


async def test_unknown_probe_location_is_rejected() -> None:
    with pytest.raises(ProbeLocationError):
        await _acquire("RB4-S01", MeasurementFunction.DC_VOLTAGE, "U9.1", "TP1", POWERED)
    with pytest.raises(ProbeLocationError):
        await _acquire("RB4-S01", MeasurementFunction.DC_VOLTAGE, "U1.99", "TP1", POWERED)


def test_public_view_hides_faults() -> None:
    from fwc_simulator import SCENARIOS

    for scenario in SCENARIOS:
        view = scenario.public_view()
        assert "faults" not in view
        text = str(view).lower()
        for leak in ("stuck", "shorted", "coil open", "channel open", "fuse_open",
                     "regulator_output", "driver_channel", "control_signal_missing", "c7"):
            assert leak not in text, (scenario.scenario_id, leak)
