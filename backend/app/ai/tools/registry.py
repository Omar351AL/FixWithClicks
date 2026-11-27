"""Central tool registry.

Only tools with genuine operational support are AVAILABLE. Planned tools are registered
as UNAVAILABLE with a reason so they are visible (UI, MCP adapter, docs) but can never be
offered to or executed by a model.

The registry is independent of MCP and of any AI provider.
"""

from __future__ import annotations

from functools import lru_cache

from app.ai.providers.base import ToolSpec
from app.ai.tools import arguments as a
from app.ai.tools.framework import ToolAvailability, ToolCategory, ToolDefinition
from app.ai.tools.handlers.information import (
    BoardDocumentationHandler,
    ComponentInformationHandler,
    InstrumentCapabilitiesHandler,
    MeasurementHistoryHandler,
)
from app.ai.tools.handlers.measurement import MeasurementHandler
from app.ai.tools.handlers.technician import (
    ConfirmationHandler,
    TechnicianActionHandler,
    TextInputHandler,
)
from app.ai.tools.handlers.workflow import (
    CompleteSessionHandler,
    DiagnosisHandler,
    HypothesisHandler,
    ObservationHandler,
    RepairHandler,
    VerificationHandler,
)
from fwc_instruments import MeasurementFunction

C = ToolCategory
_MEASUREMENT_OUTPUT = (
    "status (completed | not_performed | failed), measurement_id, function, probes, display, "
    "value (SI), unit, overload, continuity, source_type, power_state."
)
_TECH_TIMEOUT = (
    "No timeout: the session waits for the technician and can be paused or cancelled at any time."
)

_FUNCTION_TOOLS: dict[str, MeasurementFunction] = {
    "measure_voltage": MeasurementFunction.DC_VOLTAGE,
    "measure_resistance": MeasurementFunction.RESISTANCE,
    "test_continuity": MeasurementFunction.CONTINUITY,
    "test_diode": MeasurementFunction.DIODE,
}

_MEASUREMENT_DESCRIPTIONS = {
    "measure_voltage": (
        "Measure DC voltage between two probe points on the energised board. The technician "
        "places the probes as specified; the reading is returned."
    ),
    "measure_resistance": (
        "Measure resistance between two points. Requires the technician to have confirmed the "
        "circuit is de-energised. In-circuit readings include parallel paths."
    ),
    "test_continuity": (
        "Continuity test between two points (beeper threshold about 30 Ohm). Requires a "
        "de-energised circuit."
    ),
    "test_diode": (
        "Diode test with the RED probe on the anode side and BLACK on the cathode side. Returns "
        "the forward voltage or OL. Requires a de-energised circuit."
    ),
}


def _measurement_tool(name: str) -> ToolDefinition:
    fn = _FUNCTION_TOOLS[name]
    safety = ["instrument_capability", "instrument_connected", "probe_location_valid",
              "no_unjustified_repeat", "technician_confirmation"]
    if fn is not MeasurementFunction.DC_VOLTAGE:
        safety.insert(0, "circuit_de_energized")
    return ToolDefinition(
        name=name,
        category=C.MEASUREMENT,
        description=_MEASUREMENT_DESCRIPTIONS[name],
        input_model=a.MeasurementArgs,
        output_description=_MEASUREMENT_OUTPUT,
        required_capabilities=(f"measurement.{fn.value}",),
        safety_prerequisites=tuple(safety),
        timeout_seconds=30.0,
        timeout_behavior="Instrument acquisition times out after 30 s; " + _TECH_TIMEOUT,
        handler=MeasurementHandler(fn),
    )


def _unavailable(name: str, category: ToolCategory, description: str, reason: str) -> ToolDefinition:
    return ToolDefinition(
        name=name,
        category=category,
        description=description,
        input_model=None,
        output_description="Not available.",
        availability=ToolAvailability.UNAVAILABLE,
        unavailable_reason=reason,
    )


_NO_INSTRUMENT = "No connected instrument with this capability is supported yet (Phase 3+)."
_ACTIVE = "Active stimulus is disabled until supported hardware and safety controls exist."
_EMBEDDED = "Embedded-systems interfaces are planned for Phase 6."


def build_tools() -> list[ToolDefinition]:
    tools: list[ToolDefinition] = [_measurement_tool(n) for n in _FUNCTION_TOOLS]
    tools += [
        ToolDefinition(
            name="request_technician_action",
            category=C.TECHNICIAN,
            description=(
                "Ask the technician to perform a physical action: connect_power, "
                "disconnect_power, isolate_pin (lift a pin, target DESIGNATOR.PIN), restore_pin, "
                "replace_component (target DESIGNATOR), inspect, adjust_setup or other. The "
                "tracked power state changes only after the technician confirms."
            ),
            input_model=a.TechnicianActionArgs,
            output_description="status (completed | declined), action_kind, power_state, technician_note.",
            safety_prerequisites=("rework_requires_de_energized", "technician_confirmation",
                                  "low_voltage_only"),
            timeout_behavior=_TECH_TIMEOUT,
            handler=TechnicianActionHandler(),
        ),
        ToolDefinition(
            name="request_confirmation",
            category=C.TECHNICIAN,
            description="Ask the technician a yes/no question about the device or setup.",
            input_model=a.ConfirmationArgs,
            output_description="status, answer (bool), note.",
            timeout_behavior=_TECH_TIMEOUT,
            handler=ConfirmationHandler(),
        ),
        ToolDefinition(
            name="request_component_marking",
            category=C.TECHNICIAN,
            description="Ask the technician to read the markings printed on a component.",
            input_model=a.ComponentMarkingArgs,
            output_description="status, text.",
            timeout_behavior=_TECH_TIMEOUT,
            handler=TextInputHandler("marking"),
        ),
        ToolDefinition(
            name="request_board_information",
            category=C.TECHNICIAN,
            description="Ask the technician for board or setup information you cannot measure.",
            input_model=a.BoardInformationArgs,
            output_description="status, text.",
            timeout_behavior=_TECH_TIMEOUT,
            handler=TextInputHandler("board"),
        ),
        ToolDefinition(
            name="get_board_documentation",
            category=C.INFORMATION,
            description="Return the board documentation (components, pins, nets) if on file.",
            input_model=None,
            output_description="available, documentation or technician_description.",
            handler=BoardDocumentationHandler(),
        ),
        ToolDefinition(
            name="get_component_information",
            category=C.INFORMATION,
            description=(
                "Look up a part in the component library: pinout, sourced characteristics and "
                "test procedures, with verification status."
            ),
            input_model=a.PartNumberArgs,
            output_description="found, characteristics with source references, verification_status.",
            handler=ComponentInformationHandler(),
        ),
        ToolDefinition(
            name="get_pinout",
            category=C.INFORMATION,
            description="Return package pinouts for a part from the component library.",
            input_model=a.PartNumberArgs,
            output_description="found, packages.",
            handler=ComponentInformationHandler(pinout_only=True),
        ),
        ToolDefinition(
            name="get_measurement_history",
            category=C.INFORMATION,
            description="Return measurements already recorded in this session.",
            input_model=a.HistoryArgs,
            output_description="count, measurements.",
            handler=MeasurementHistoryHandler(),
        ),
        ToolDefinition(
            name="get_instrument_capabilities",
            category=C.INFORMATION,
            description="Return the functions and status of the session's instrument.",
            input_model=None,
            output_description="functions, connection_state, source_type, power_state.",
            handler=InstrumentCapabilitiesHandler(),
        ),
        ToolDefinition(
            name="record_observation",
            category=C.WORKFLOW,
            description=(
                "Record an observation. basis must distinguish observed measurements, "
                "confirmed facts and your interpretations."
            ),
            input_model=a.ObservationArgs,
            output_description="status, observation_id.",
            handler=ObservationHandler(),
        ),
        ToolDefinition(
            name="update_hypothesis",
            category=C.WORKFLOW,
            description="Create or update a diagnostic hypothesis (key H1, H2, ...).",
            input_model=a.HypothesisArgs,
            output_description="status, key.",
            handler=HypothesisHandler(),
        ),
        ToolDefinition(
            name="submit_diagnosis",
            category=C.WORKFLOW,
            description=(
                "Submit the diagnostic conclusion with outcome, root cause, faulty components "
                "(confirmed or suspected), evidence with basis, alternatives and uncertainties."
            ),
            input_model=a.DiagnosisArgs,
            output_description="status, diagnosis_id.",
            handler=DiagnosisHandler(),
        ),
        ToolDefinition(
            name="recommend_repair",
            category=C.WORKFLOW,
            description="Record recommended repair actions and post-repair verification steps.",
            input_model=a.RepairArgs,
            output_description="status, repair_id.",
            handler=RepairHandler(),
        ),
        ToolDefinition(
            name="request_verification",
            category=C.WORKFLOW,
            description="Ask the technician to perform and report post-repair verification checks.",
            input_model=a.VerificationArgs,
            output_description="status, result (pass | fail | partial), note.",
            timeout_behavior=_TECH_TIMEOUT,
            handler=VerificationHandler(),
        ),
        ToolDefinition(
            name="complete_session",
            category=C.WORKFLOW,
            description=(
                "Finish the session after submit_diagnosis. The technician reviews the "
                "conclusion and either accepts it or asks you to continue."
            ),
            input_model=a.CompleteSessionArgs,
            output_description="status (accepted | continue_investigation), technician_note.",
            safety_prerequisites=("diagnosis_before_completion",),
            timeout_behavior=_TECH_TIMEOUT,
            handler=CompleteSessionHandler(),
        ),
    ]
    tools += [
        _unavailable("measure_current", C.MEASUREMENT, "Measure current.", _NO_INSTRUMENT),
        _unavailable("measure_capacitance", C.MEASUREMENT, "Measure capacitance.", _NO_INSTRUMENT),
        _unavailable("measure_frequency", C.MEASUREMENT, "Measure frequency.", _NO_INSTRUMENT),
        _unavailable("capture_waveform", C.MEASUREMENT, "Capture an oscilloscope waveform.",
                     _NO_INSTRUMENT),
        _unavailable("analyze_waveform", C.MEASUREMENT, "Analyse a captured waveform.",
                     "Depends on capture_waveform."),
        _unavailable("measure_impedance", C.MEASUREMENT, "Measure impedance.", _NO_INSTRUMENT),
        _unavailable("generate_signal", C.SIGNAL, "Generate a test signal.", _ACTIVE),
        _unavailable("apply_test_signal", C.SIGNAL, "Apply a stimulus to the circuit.", _ACTIVE),
        _unavailable("capture_logic", C.SIGNAL, "Capture logic-analyser data.", _NO_INSTRUMENT),
        _unavailable("decode_protocol", C.SIGNAL, "Decode a captured protocol.", _NO_INSTRUMENT),
        _unavailable("scan_ic_pins", C.SIGNAL, "Scan IC pins through a test clip.",
                     "Requires the IC clip and switching matrix (Phase 5)."),
        _unavailable("acquire_vi_signature", C.SIGNAL, "Acquire an analog V-I signature.", _ACTIVE),
        _unavailable("get_datasheet", C.INFORMATION, "Retrieve a datasheet document.",
                     "Document ingestion is planned (Phase 6)."),
        _unavailable("search_documentation", C.INFORMATION, "Search technical documents.",
                     "Document ingestion is planned (Phase 6)."),
        _unavailable("inspect_board_image", C.INFORMATION, "Analyse a PCB photograph.",
                     "Image upload and vision analysis are not implemented yet."),
        _unavailable("compare_measurements", C.INFORMATION, "Compare against references.",
                     "Reference measurement database is not implemented yet."),
        _unavailable("request_photo", C.TECHNICIAN, "Ask for a board photograph.",
                     "Image upload is not implemented yet."),
        _unavailable("request_probe_placement", C.TECHNICIAN, "Stand-alone probe placement.",
                     "Probe placement is part of every measurement tool in this release."),
        *(
            _unavailable(n, C.EMBEDDED, d, _EMBEDDED)
            for n, d in (
                ("read_uart_output", "Read UART output."),
                ("analyze_i2c", "Analyse I2C traffic."),
                ("analyze_spi", "Analyse SPI traffic."),
                ("analyze_can", "Analyse CAN traffic."),
                ("connect_debug_interface", "Attach to JTAG/SWD."),
                ("inspect_processor_state", "Inspect processor state."),
                ("perform_boundary_scan", "Perform a boundary scan."),
            )
        ),
    ]
    return tools


class ToolRegistry:
    def __init__(self, tools: list[ToolDefinition]) -> None:
        names = [t.name for t in tools]
        if len(names) != len(set(names)):
            raise ValueError("Duplicate tool names in registry")
        self._tools = {t.name: t for t in tools}

    def get(self, name: str) -> ToolDefinition | None:
        return self._tools.get(name)

    def all(self) -> list[ToolDefinition]:
        return list(self._tools.values())

    def available_for(self, functions: frozenset[MeasurementFunction]) -> list[ToolDefinition]:
        """Tools offered to a model, filtered by the session instrument's real capabilities."""
        result: list[ToolDefinition] = []
        for tool in self._tools.values():
            if tool.availability is not ToolAvailability.AVAILABLE:
                continue
            fn = _FUNCTION_TOOLS.get(tool.name)
            if fn is not None and fn not in functions:
                continue
            result.append(tool)
        return result

    def specs_for(self, functions: frozenset[MeasurementFunction]) -> list[ToolSpec]:
        return [
            ToolSpec(t.name, t.description, t.parameters_schema())
            for t in self.available_for(functions)
        ]


@lru_cache
def get_tool_registry() -> ToolRegistry:
    return ToolRegistry(build_tools())
