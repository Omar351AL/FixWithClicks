"""Technician coordination tools.

These tools produce instructions for a person. Physical actions change the tracked
power state and board state only after the technician confirms them.
"""

from __future__ import annotations

from typing import Any

from app.ai.tools.arguments import (
    REWORK_ACTIONS,
    BoardInformationArgs,
    ComponentMarkingArgs,
    ConfirmationArgs,
    TechnicianActionArgs,
    TechnicianActionKind,
)
from app.ai.tools.framework import (
    Completed,
    NeedsTechnician,
    Rejected,
    ToolContext,
    ToolHandler,
    ToolOutcome,
)
from app.ai.tools.handlers.measurement import session_board
from app.ai.tools.safety import PowerState, require_de_energized
from app.diagnostics.models import TechnicianRequest
from app.sessions.models import ToolInvocation
from fwc_instruments import InstrumentError, ProbePoint
from fwc_simulator import PhysicalAction, PhysicalState, get_scenario

_ACTION_TITLES = {
    TechnicianActionKind.CONNECT_POWER: "Connect power",
    TechnicianActionKind.DISCONNECT_POWER: "Disconnect power",
    TechnicianActionKind.ISOLATE_PIN: "Isolate (lift) pin",
    TechnicianActionKind.RESTORE_PIN: "Restore pin",
    TechnicianActionKind.REPLACE_COMPONENT: "Replace component",
    TechnicianActionKind.INSPECT: "Inspect",
    TechnicianActionKind.ADJUST_SETUP: "Adjust test setup",
    TechnicianActionKind.OTHER: "Technician action",
}

_CONFIRM_LABELS = {
    TechnicianActionKind.CONNECT_POWER: "Power is connected and switched on",
    TechnicianActionKind.DISCONNECT_POWER: "Power is disconnected and the board is de-energised",
    TechnicianActionKind.ISOLATE_PIN: "The pin is lifted and isolated from its pad",
    TechnicianActionKind.RESTORE_PIN: "The pin is re-soldered to its pad",
    TechnicianActionKind.REPLACE_COMPONENT: "The component has been replaced",
}

_SIM_ACTIONS = {
    TechnicianActionKind.CONNECT_POWER: PhysicalAction.CONNECT_POWER,
    TechnicianActionKind.DISCONNECT_POWER: PhysicalAction.DISCONNECT_POWER,
    TechnicianActionKind.ISOLATE_PIN: PhysicalAction.ISOLATE_PIN,
    TechnicianActionKind.RESTORE_PIN: PhysicalAction.RESTORE_PIN,
    TechnicianActionKind.REPLACE_COMPONENT: PhysicalAction.REPLACE_COMPONENT,
}

_SAFETY_NOTES = {
    TechnicianActionKind.DISCONNECT_POWER: (
        "Switch off the supply, unplug it from the board and allow capacitors to discharge "
        "before confirming."
    ),
    TechnicianActionKind.CONNECT_POWER: (
        "Use only the isolated low-voltage bench supply specified for this board."
    ),
}


def _declined(request: TechnicianRequest) -> Completed:
    note = (request.response or {}).get("note")
    return Completed({"status": "declined", "technician_note": note})


class TechnicianActionHandler(ToolHandler):
    async def start(
        self, ctx: ToolContext, inv: ToolInvocation, args: TechnicianActionArgs
    ) -> ToolOutcome:
        kind = args.action_kind
        if kind in REWORK_ACTIONS:
            problem = require_de_energized(ctx.session.power_state, _ACTION_TITLES[kind])
            if problem:
                return Rejected(problem, "rework_requires_de_energized")
        board = session_board(ctx)
        target = args.target.upper() if args.target else None
        if board is not None and target:
            designator, _, pin = target.partition(".")
            try:
                if pin:
                    board.pin_ref(ProbePoint(designator, pin))
                elif board.component(designator) is None:
                    return Rejected(f"Component {designator} is not on this board.", "probe_location_valid")
            except InstrumentError as exc:
                return Rejected(str(exc), "probe_location_valid")
        details: dict[str, Any] = {
            "action_kind": kind.value,
            "target": target,
            "reason": args.reason,
            "confirmation_label": _CONFIRM_LABELS.get(kind, "Done"),
            "safety_note": _SAFETY_NOTES.get(kind),
        }
        title = _ACTION_TITLES[kind] + (f": {target}" if target else "")
        return NeedsTechnician("technician_action", title, args.instruction, details)

    async def resume(
        self,
        ctx: ToolContext,
        inv: ToolInvocation,
        args: TechnicianActionArgs,
        request: TechnicianRequest,
    ) -> ToolOutcome:
        if request.status == "declined":
            return _declined(request)
        s = ctx.session
        kind = args.action_kind
        if kind is TechnicianActionKind.CONNECT_POWER:
            s.power_state = PowerState.ENERGIZED
        elif kind is TechnicianActionKind.DISCONNECT_POWER:
            s.power_state = PowerState.DE_ENERGIZED
        if kind in _SIM_ACTIONS:
            default_powered = True
            if s.simulator_scenario_id:
                default_powered = get_scenario(s.simulator_scenario_id).initially_powered
            state = PhysicalState.from_dict(s.board_state, default_powered=default_powered)
            s.board_state = state.apply(_SIM_ACTIONS[kind], args.target).to_dict()
        if kind is not TechnicianActionKind.INSPECT:
            s.board_state_revision += 1
        note = (request.response or {}).get("note")
        ctx.timeline.record(
            s,
            "technician.action_completed",
            f"Technician completed: {request.title}",
            actor="technician",
            payload={"action_kind": kind.value, "target": args.target, "note": note},
        )
        return Completed(
            {
                "status": "completed",
                "action_kind": kind.value,
                "target": args.target,
                "power_state": s.power_state,
                "technician_note": note,
            }
        )


class ConfirmationHandler(ToolHandler):
    async def start(self, ctx: ToolContext, inv: ToolInvocation, args: ConfirmationArgs) -> ToolOutcome:
        return NeedsTechnician(
            "confirmation", "Question for the technician", args.question, {"reason": args.reason}
        )

    async def resume(
        self, ctx: ToolContext, inv: ToolInvocation, args: ConfirmationArgs, request: TechnicianRequest
    ) -> ToolOutcome:
        if request.status == "declined":
            return _declined(request)
        r = request.response or {}
        return Completed({"status": "answered", "answer": bool(r.get("answer")), "note": r.get("note")})


class TextInputHandler(ToolHandler):
    """request_component_marking and request_board_information."""

    def __init__(self, mode: str) -> None:
        self.mode = mode

    async def start(self, ctx: ToolContext, inv: ToolInvocation, args: Any) -> ToolOutcome:
        if isinstance(args, ComponentMarkingArgs):
            return NeedsTechnician(
                "text_input",
                f"Read markings on {args.designator.upper()}",
                args.instruction,
                {"designator": args.designator.upper(), "input_label": "Markings as printed"},
            )
        assert isinstance(args, BoardInformationArgs)
        return NeedsTechnician(
            "text_input", "Board information needed", args.question, {"input_label": "Answer"}
        )

    async def resume(
        self, ctx: ToolContext, inv: ToolInvocation, args: Any, request: TechnicianRequest
    ) -> ToolOutcome:
        if request.status == "declined":
            return _declined(request)
        return Completed({"status": "answered", "text": (request.response or {}).get("text", "")})
