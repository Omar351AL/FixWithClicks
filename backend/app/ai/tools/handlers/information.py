"""Diagnostic information tools (read-only)."""

from __future__ import annotations

from typing import Any

from app.ai.tools.arguments import HistoryArgs, PartNumberArgs
from app.ai.tools.framework import Completed, ToolContext, ToolHandler, ToolOutcome
from app.ai.tools.handlers.measurement import session_board
from app.measurements.service import list_measurements, measurement_for_model
from app.sessions.models import ToolInvocation

_NOT_FOUND = (
    "No record for this part number in the FixWithClicks component library. Do not assume "
    "specifications; ask the technician for the datasheet or markings if they matter."
)


class BoardDocumentationHandler(ToolHandler):
    async def start(self, ctx: ToolContext, inv: ToolInvocation, args: Any) -> ToolOutcome:
        board = session_board(ctx)
        if board is not None:
            return Completed({"available": True, "documentation": board.public_documentation()})
        return Completed(
            {
                "available": False,
                "message": "No schematic or netlist is on file for this board.",
                "technician_description": ctx.session.device_description,
                "board_identifier": ctx.session.board_identifier,
            }
        )


class ComponentInformationHandler(ToolHandler):
    def __init__(self, pinout_only: bool = False) -> None:
        self.pinout_only = pinout_only

    async def start(self, ctx: ToolContext, inv: ToolInvocation, args: PartNumberArgs) -> ToolOutcome:
        record = ctx.components.find(args.part_number)
        if record is None:
            return Completed({"found": False, "message": _NOT_FOUND})
        base = {
            "found": True,
            "part_number": record["part_number"],
            "manufacturer": record["manufacturer"],
            "verification_status": record["verification_status"],
            "verification_note": record["verification_note"],
            "sources": record["sources"],
        }
        if self.pinout_only:
            return Completed({**base, "packages": record["packages"]})
        return Completed(
            {
                **base,
                "category": record["category"],
                "description": record["description"],
                "packages": record["packages"],
                "characteristics": record["characteristics"],
                "test_procedures": record["test_procedures"],
            }
        )


class MeasurementHistoryHandler(ToolHandler):
    async def start(self, ctx: ToolContext, inv: ToolInvocation, args: HistoryArgs) -> ToolOutcome:
        rows = await list_measurements(ctx.db, ctx.session.id)
        recent = rows[-args.limit :]
        return Completed(
            {"count": len(rows), "measurements": [measurement_for_model(m) for m in recent]}
        )


class InstrumentCapabilitiesHandler(ToolHandler):
    async def start(self, ctx: ToolContext, inv: ToolInvocation, args: Any) -> ToolOutcome:
        descriptor = ctx.instruments.get(ctx.session.instrument_id)
        if descriptor is None:
            return Completed({"available": False})
        d = descriptor.to_dict()
        return Completed(
            {
                "instrument_id": d["instrument_id"],
                "name": d["name"],
                "source_type": d["source_type"],
                "functions": d["functions"],
                "connection_state": d["connection_state"],
                "waveform_capture": d["waveform_capture"],
                "notes": d["notes"],
                "power_state": ctx.session.power_state,
            }
        )
