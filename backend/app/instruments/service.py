"""Instrument registry and runtime for the backend.

Instruments available to sessions in this release:

* ``sim-dmm-01`` - simulated multimeter (``fwc_simulator``), readings labelled SIMULATED;
* ``manual-entry`` - technician reads any laboratory meter and types the value in.

Physical instruments connected by USB/serial live on the technician's computer and will
be reached through the local hardware bridge (``apps/hardware-bridge``), which is not
implemented yet. The ZOYI ZT-703S entry is listed for transparency with driver status
``not_implemented``; it is never presented as connected.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from fwc_instruments import (
    InstrumentNotConnectedError,
    MeasurementFunction,
    MeasurementRequest,
    Reading,
    SourceType,
)
from fwc_simulator import PhysicalState, SimulatedMultimeter, get_scenario
from fwc_simulator.instruments.simulated_multimeter import (
    SIMULATED_DMM_CAPABILITIES,
    SIMULATED_DMM_ID,
    SIMULATED_DMM_IDENTITY,
)

MANUAL_ENTRY_ID = "manual-entry"
ZOYI_ZT703S_ID = "zoyi-zt703s"

MANUAL_FUNCTIONS = frozenset(
    {
        MeasurementFunction.DC_VOLTAGE,
        MeasurementFunction.RESISTANCE,
        MeasurementFunction.CONTINUITY,
        MeasurementFunction.DIODE,
    }
)

FUNCTION_LABELS = {
    MeasurementFunction.DC_VOLTAGE: "DC voltage",
    MeasurementFunction.AC_VOLTAGE: "AC voltage",
    MeasurementFunction.DC_CURRENT: "DC current",
    MeasurementFunction.RESISTANCE: "Resistance",
    MeasurementFunction.CONTINUITY: "Continuity",
    MeasurementFunction.DIODE: "Diode test",
    MeasurementFunction.CAPACITANCE: "Capacitance",
    MeasurementFunction.FREQUENCY: "Frequency",
    MeasurementFunction.WAVEFORM: "Waveform capture",
}


@dataclass(slots=True)
class InstrumentDescriptor:
    instrument_id: str
    name: str
    kind: str
    manufacturer: str
    model: str
    transport: str
    source_type: str
    functions: list[str]
    driver_status: str
    connection_state: str
    firmware_version: str | None = None
    serial_number: str | None = None
    remote_function_selection: bool = False
    remote_trigger: bool = False
    waveform_capture: bool = False
    notes: str = ""
    settings: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "instrument_id": self.instrument_id,
            "name": self.name,
            "kind": self.kind,
            "manufacturer": self.manufacturer,
            "model": self.model,
            "transport": self.transport,
            "source_type": self.source_type,
            "functions": self.functions,
            "function_labels": {
                f: FUNCTION_LABELS[MeasurementFunction(f)] for f in self.functions
            },
            "driver_status": self.driver_status,
            "connection_state": self.connection_state,
            "firmware_version": self.firmware_version,
            "serial_number": self.serial_number,
            "remote_function_selection": self.remote_function_selection,
            "remote_trigger": self.remote_trigger,
            "waveform_capture": self.waveform_capture,
            "notes": self.notes,
            "settings": self.settings,
        }


class InstrumentManager:
    def __init__(self) -> None:
        self._simulator_connected = True

    # ------------------------------------------------------------------ registry
    def list(self) -> list[InstrumentDescriptor]:
        caps = SIMULATED_DMM_CAPABILITIES
        return [
            InstrumentDescriptor(
                instrument_id=SIMULATED_DMM_ID,
                name="Simulated multimeter",
                kind=SIMULATED_DMM_IDENTITY.kind,
                manufacturer=SIMULATED_DMM_IDENTITY.manufacturer,
                model=SIMULATED_DMM_IDENTITY.model,
                transport="in_process",
                source_type=SourceType.SIMULATED.value,
                functions=sorted(f.value for f in caps.functions),
                driver_status="available",
                connection_state="connected" if self._simulator_connected else "disconnected",
                firmware_version=SIMULATED_DMM_IDENTITY.firmware_version,
                serial_number=SIMULATED_DMM_IDENTITY.serial_number,
                remote_function_selection=caps.remote_function_selection,
                remote_trigger=caps.remote_trigger,
                waveform_capture=caps.waveform_capture,
                notes=caps.notes + " All readings are simulated and labelled as such.",
            ),
            InstrumentDescriptor(
                instrument_id=MANUAL_ENTRY_ID,
                name="Manual measurement entry",
                kind="manual",
                manufacturer="Technician's own instrument",
                model="Any multimeter",
                transport="human",
                source_type=SourceType.MANUAL_ENTRY.value,
                functions=sorted(f.value for f in MANUAL_FUNCTIONS),
                driver_status="available",
                connection_state="connected",
                notes=(
                    "The technician performs the measurement with any laboratory meter and "
                    "types the displayed reading. Accuracy depends on that instrument."
                ),
            ),
            InstrumentDescriptor(
                instrument_id=ZOYI_ZT703S_ID,
                name="ZOYI ZT-703S",
                kind="oscilloscope_multimeter",
                manufacturer="ZOYI",
                model="ZT-703S",
                transport="usb (to be determined)",
                source_type=SourceType.REAL_INSTRUMENT.value,
                functions=[],
                driver_status="not_implemented",
                connection_state="unavailable",
                notes=(
                    "Candidate instrument under research (Phase 3). Its remote-control and data "
                    "interfaces are not yet verified, so no driver is available and no "
                    "capabilities are claimed."
                ),
            ),
        ]

    def get(self, instrument_id: str) -> InstrumentDescriptor | None:
        return next((i for i in self.list() if i.instrument_id == instrument_id), None)

    def selectable_for_sessions(self) -> list[str]:
        return [SIMULATED_DMM_ID, MANUAL_ENTRY_ID]

    def functions_for(self, instrument_id: str) -> frozenset[MeasurementFunction]:
        if instrument_id == SIMULATED_DMM_ID:
            return SIMULATED_DMM_CAPABILITIES.functions
        if instrument_id == MANUAL_ENTRY_ID:
            return MANUAL_FUNCTIONS
        return frozenset()

    def is_connected(self, instrument_id: str) -> bool:
        if instrument_id == SIMULATED_DMM_ID:
            return self._simulator_connected
        return instrument_id == MANUAL_ENTRY_ID

    def set_connected(self, instrument_id: str, connected: bool) -> InstrumentDescriptor:
        if instrument_id != SIMULATED_DMM_ID:
            raise ValueError("Only the simulated instrument supports connect/disconnect in this release")
        self._simulator_connected = connected
        descriptor = self.get(instrument_id)
        assert descriptor is not None
        return descriptor

    # ------------------------------------------------------------------ acquisition
    async def acquire_simulated(
        self, scenario_id: str, board_state: dict[str, Any], request: MeasurementRequest
    ) -> Reading:
        if not self._simulator_connected:
            raise InstrumentNotConnectedError("The simulated multimeter is disconnected")
        scenario = get_scenario(scenario_id)
        state = PhysicalState.from_dict(board_state, default_powered=scenario.initially_powered)
        dmm = SimulatedMultimeter(scenario, state, connected=True)
        return await dmm.acquire(request)
