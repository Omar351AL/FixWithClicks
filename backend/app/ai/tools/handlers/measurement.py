"""Electrical measurement tools: measure_voltage, measure_resistance, test_continuity, test_diode.

Flow: validate (capability, connection, safety, probe locations, duplicate) -> ask the
technician to place probes (simulated instrument) or to measure and type the reading
(manual entry) -> acquire/record the reading -> return a compact result to the model.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from app.ai.tools.arguments import MeasurementArgs, ProbeArg
from app.ai.tools.framework import (
    Completed,
    NeedsTechnician,
    Rejected,
    ToolContext,
    ToolHandler,
    ToolOutcome,
)
from app.ai.tools.safety import require_de_energized
from app.diagnostics.models import TechnicianRequest
from app.instruments.service import FUNCTION_LABELS, MANUAL_ENTRY_ID
from app.measurements.models import Measurement
from app.measurements.service import measurement_for_model, probe_to_dict, record_measurement
from app.measurements.units import accepted_units
from app.sessions.models import ToolInvocation
from app.sessions.state_machine import SessionStage
from fwc_instruments import (
    InstrumentError,
    MeasurementFunction,
    MeasurementRequest,
    ProbePoint,
    Reading,
    SourceType,
)
from fwc_instruments.base.types import FUNCTION_UNITS
from fwc_simulator import RB4_BOARD, get_scenario

DE_ENERGISED_FUNCTIONS = {
    MeasurementFunction.RESISTANCE,
    MeasurementFunction.CONTINUITY,
    MeasurementFunction.DIODE,
}

_BOARDS = {RB4_BOARD.board_id: RB4_BOARD}

_METER_SETUP = {
    MeasurementFunction.DC_VOLTAGE: "Set the meter to DC voltage (auto-range).",
    MeasurementFunction.RESISTANCE: "Set the meter to resistance (Ohm, auto-range).",
    MeasurementFunction.CONTINUITY: "Set the meter to continuity (beeper).",
    MeasurementFunction.DIODE: "Set the meter to diode test.",
}


def to_probe(arg: ProbeArg) -> ProbePoint:
    return ProbePoint(arg.designator.upper(), arg.pin, arg.label)


def session_board(ctx: ToolContext):  # type: ignore[no-untyped-def]
    if not ctx.session.simulator_scenario_id:
        return None
    return _BOARDS.get(get_scenario(ctx.session.simulator_scenario_id).board_id)


class MeasurementHandler(ToolHandler):
    def __init__(self, function: MeasurementFunction) -> None:
        self.function = function

    async def start(self, ctx: ToolContext, inv: ToolInvocation, args: MeasurementArgs) -> ToolOutcome:
        s = ctx.session
        fn = self.function
        label = FUNCTION_LABELS[fn]
        if fn not in ctx.instruments.functions_for(s.instrument_id):
            return Rejected(
                f"The session instrument ({s.instrument_id}) does not support {label}.",
                "instrument_capability",
            )
        if not ctx.instruments.is_connected(s.instrument_id):
            return Rejected(f"Instrument {s.instrument_id} is not connected.", "instrument_connected")
        if fn in DE_ENERGISED_FUNCTIONS:
            problem = require_de_energized(s.power_state, label)
            if problem:
                return Rejected(problem, "circuit_de_energized")

        pos, neg = to_probe(args.positive_probe), to_probe(args.negative_probe)
        if pos.ref == neg.ref:
            return Rejected("Positive and negative probes are on the same point.", "probe_location_valid")
        board = session_board(ctx)
        if board is not None:
            try:
                for probe in (pos, neg):
                    board.pin_ref(probe)
            except InstrumentError as exc:
                return Rejected(str(exc), "probe_location_valid")

        duplicate = await self._find_duplicate(ctx, pos, neg)
        if duplicate is not None and not args.repeat_reason:
            return Rejected(
                f"An identical {label} measurement ({pos.ref} to {neg.ref}) was already taken in "
                f"the current circuit state: measurement_id={duplicate.id}, "
                f"reading={duplicate.display_value}. Use that result, or give repeat_reason.",
                "no_unjustified_repeat",
            )

        if s.stage == SessionStage.INTAKE:
            s.stage = SessionStage.INVESTIGATION
        manual = s.instrument_id == MANUAL_ENTRY_ID
        steps = [
            _METER_SETUP[fn],
            f"Place the RED probe on {pos.describe()}.",
            f"Place the BLACK probe on {neg.describe()}.",
        ]
        if fn in DE_ENERGISED_FUNCTIONS:
            steps.insert(0, "Keep the board disconnected from power for this measurement.")
        steps.append(
            "Read the display and enter the value exactly as shown."
            if manual
            else "Confirm when both probes are making good contact."
        )
        details: dict[str, Any] = {
            "function": fn.value,
            "function_label": label,
            "positive": probe_to_dict(pos),
            "negative": probe_to_dict(neg),
            "purpose": args.purpose,
            "steps": steps,
            "instrument_id": s.instrument_id,
            "source_type": (
                SourceType.MANUAL_ENTRY.value if manual else SourceType.SIMULATED.value
            ),
            "requires_de_energized": fn in DE_ENERGISED_FUNCTIONS,
        }
        title = f"{label}: {pos.ref} to {neg.ref}"
        if manual:
            details["accepted_units"] = accepted_units(fn)
            return NeedsTechnician(
                "manual_measurement", title, " ".join(steps), details, "WAITING_FOR_MEASUREMENT"
            )
        return NeedsTechnician("probe_placement", title, " ".join(steps), details)

    async def _find_duplicate(
        self, ctx: ToolContext, pos: ProbePoint, neg: ProbePoint
    ) -> Measurement | None:
        s = ctx.session
        rows = await ctx.db.scalars(
            select(Measurement).where(
                Measurement.session_id == s.id,
                Measurement.measurement_type == self.function.value,
                Measurement.board_state_revision == s.board_state_revision,
                Measurement.power_state == s.power_state,
            )
        )
        for m in rows:
            if m.positive_probe.get("ref") == pos.ref and m.negative_probe.get("ref") == neg.ref:
                return m
        return None

    async def resume(
        self, ctx: ToolContext, inv: ToolInvocation, args: MeasurementArgs, request: TechnicianRequest
    ) -> ToolOutcome:
        s = ctx.session
        response = request.response or {}
        if request.status == "declined":
            return Completed(
                {
                    "status": "not_performed",
                    "reason": response.get("note") or "The technician could not perform it.",
                }
            )
        pos, neg = to_probe(args.positive_probe), to_probe(args.negative_probe)
        if s.instrument_id == MANUAL_ENTRY_ID:
            r = response["reading"]
            reading = Reading(
                function=self.function,
                value=r["value"],
                unit=r["unit"],
                display=r["display"],
                source_type=SourceType.MANUAL_ENTRY,
                overload=r["overload"],
                continuity=r.get("continuity"),
                quality="technician_entered",
                raw={"entered": r.get("entered")},
            )
        else:
            assert s.simulator_scenario_id is not None
            try:
                reading = await ctx.instruments.acquire_simulated(
                    s.simulator_scenario_id,
                    s.board_state,
                    MeasurementRequest(
                        self.function, pos, neg, sequence=s.measurement_sequence + 1
                    ),
                )
            except InstrumentError as exc:
                return Completed({"status": "failed", "error": str(exc)})
        if reading.unit != FUNCTION_UNITS[self.function]:
            return Completed({"status": "failed", "error": "Instrument returned an unexpected unit"})
        measurement = record_measurement(
            ctx.db,
            s,
            reading=reading,
            positive=pos,
            negative=neg,
            instrument_id=s.instrument_id,
            tool_invocation_id=inv.id,
            purpose=args.purpose,
        )
        await ctx.db.flush()
        source = "SIMULATED" if reading.source_type is SourceType.SIMULATED else reading.source_type.value
        ctx.timeline.record(
            s,
            "measurement.recorded",
            f"{FUNCTION_LABELS[self.function]} {pos.ref} to {neg.ref}: {reading.display} [{source}]",
            actor="instrument",
            payload={"measurement_id": str(measurement.id), "source_type": reading.source_type.value},
        )
        return Completed({"status": "completed", **measurement_for_model(measurement)})
