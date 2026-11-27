"""Simulated digital multimeter bound to a simulated board.

Implements :class:`fwc_instruments.Instrument` so it is used through exactly the same
interface as future physical instrument drivers. Every reading is labelled
``SourceType.SIMULATED``.
"""

from __future__ import annotations

import random

from fwc_instruments import (
    ConnectionState,
    Instrument,
    InstrumentCapabilities,
    InstrumentIdentity,
    InstrumentStatus,
    MeasurementFunction,
    MeasurementRequest,
    Reading,
    SourceType,
    Uncertainty,
)
from fwc_instruments.base.errors import UnsafeMeasurementError
from fwc_instruments.base.types import FUNCTION_UNITS
from fwc_simulator.circuits.rb4_model import RB4Simulation
from fwc_simulator.instruments import dmm_display
from fwc_simulator.scenarios.model import Scenario
from fwc_simulator.state import PhysicalState

SIMULATED_DMM_ID = "sim-dmm-01"
CONTINUITY_THRESHOLD_OHMS = 30.0

SIMULATED_DMM_IDENTITY = InstrumentIdentity(
    instrument_id=SIMULATED_DMM_ID,
    kind="multimeter",
    manufacturer="FixWithClicks (simulator)",
    model="SIM-DMM-6000",
    serial_number="SIMULATED",
    firmware_version="simulator-1.0",
)

SIMULATED_DMM_CAPABILITIES = InstrumentCapabilities(
    functions=frozenset(
        {
            MeasurementFunction.DC_VOLTAGE,
            MeasurementFunction.RESISTANCE,
            MeasurementFunction.CONTINUITY,
            MeasurementFunction.DIODE,
        }
    ),
    remote_function_selection=True,
    remote_trigger=True,
    waveform_capture=False,
    channels=1,
    notes="Simulated 6000-count multimeter. Probe placement is confirmed by the technician.",
)

_SIM_SPEC = "FixWithClicks simulated DMM specification"
_UNCERTAINTY = {
    MeasurementFunction.DC_VOLTAGE: Uncertainty(0.5, 3, None, _SIM_SPEC),
    MeasurementFunction.RESISTANCE: Uncertainty(0.8, 3, None, _SIM_SPEC),
    MeasurementFunction.CONTINUITY: Uncertainty(1.0, 5, None, _SIM_SPEC),
    MeasurementFunction.DIODE: Uncertainty(1.0, 5, None, _SIM_SPEC),
}

_DE_ENERGISED_ONLY = {
    MeasurementFunction.RESISTANCE,
    MeasurementFunction.CONTINUITY,
    MeasurementFunction.DIODE,
}


class SimulatedMultimeter(Instrument):
    def __init__(self, scenario: Scenario, state: PhysicalState, *, connected: bool = True):
        self._scenario = scenario
        self._sim = RB4Simulation(scenario, state)
        self._state = ConnectionState.CONNECTED if connected else ConnectionState.DISCONNECTED

    @property
    def identity(self) -> InstrumentIdentity:
        return SIMULATED_DMM_IDENTITY

    def capabilities(self) -> InstrumentCapabilities:
        return SIMULATED_DMM_CAPABILITIES

    def status(self) -> InstrumentStatus:
        return InstrumentStatus(self._state, "in_process", "Simulated instrument")

    async def connect(self) -> None:
        self._state = ConnectionState.CONNECTED

    async def disconnect(self) -> None:
        self._state = ConnectionState.DISCONNECTED

    async def _acquire(self, request: MeasurementRequest) -> Reading:
        sim = self._sim
        pos = sim.node_for(request.positive)
        neg = sim.node_for(request.negative)
        fn = request.function
        if fn in _DE_ENERGISED_ONLY and sim.state.powered:
            raise UnsafeMeasurementError(
                "The simulated board is energised. Resistance, continuity and diode tests on a "
                "live circuit are not modelled and are unsafe on real hardware."
            )
        rng = random.Random(f"{self._scenario.seed}:{request.sequence}:{fn.value}")
        continuity: bool | None = None
        if fn is MeasurementFunction.DC_VOLTAGE:
            true_v = sim.voltage_between(pos, neg)
            noisy = true_v * (1 + rng.uniform(-0.0015, 0.0015)) + rng.uniform(-0.0004, 0.0004)
            result = dmm_display.format_voltage(noisy)
        elif fn is MeasurementFunction.RESISTANCE:
            ohms = sim.resistance(pos, neg)
            noisy_r = None if ohms is None else max(0.0, ohms * (1 + rng.uniform(-0.002, 0.002)))
            if noisy_r is not None and noisy_r < 5.0:
                noisy_r += 0.15 + rng.uniform(0.0, 0.1)  # test-lead resistance
            result = dmm_display.format_resistance(noisy_r)
        elif fn is MeasurementFunction.CONTINUITY:
            ohms = sim.resistance(pos, neg)
            noisy_c = None if ohms is None else ohms + 0.15 + rng.uniform(0.0, 0.1)
            result = dmm_display.format_continuity(noisy_c)
            continuity = noisy_c is not None and noisy_c < CONTINUITY_THRESHOLD_OHMS
        else:  # DIODE
            volts = sim.diode_reading(pos, neg)
            noisy_d = None if volts is None else volts * (1 + rng.uniform(-0.004, 0.004))
            result = dmm_display.format_diode(noisy_d)
        return Reading(
            function=fn,
            value=result.value,
            unit=FUNCTION_UNITS[fn],
            display=result.display,
            source_type=SourceType.SIMULATED,
            overload=result.overload,
            range_label=result.range_label,
            continuity=continuity,
            uncertainty=_UNCERTAINTY[fn],
            quality="ok",
            raw={
                "simulated": True,
                "display": result.display,
                "range": result.range_label,
                "positive_node": pos,
                "negative_node": neg,
            },
        )
