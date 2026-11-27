"""Builds the model context for a session.

The context contains only information a technician could legitimately provide: reported
symptoms, device details, board documentation, instrument capabilities and the power
state. Simulator ground truth (fault definitions, scenario ids) is never included.
"""

from __future__ import annotations

import json
from typing import Any

from app.ai.providers.base import Message, MessageRole
from app.instruments.service import InstrumentManager
from app.sessions.models import DiagnosticSession, SessionMessage
from fwc_simulator import RB4_BOARD, get_scenario

LANGUAGE_NAMES = {"en": "English", "ar": "Arabic"}
_BOARDS = {RB4_BOARD.board_id: RB4_BOARD}


def initial_context_text(session: DiagnosticSession, instruments: InstrumentManager) -> str:
    board_doc: dict[str, Any] | None = None
    bench_setup: str | None = None
    if session.simulator_scenario_id:
        scenario = get_scenario(session.simulator_scenario_id)
        board = _BOARDS.get(scenario.board_id)
        board_doc = board.public_documentation() if board else None
        bench_setup = scenario.public_view()["bench_setup"]
    descriptor = instruments.get(session.instrument_id)
    instrument = (
        {
            "instrument_id": descriptor.instrument_id,
            "name": descriptor.name,
            "source_type": descriptor.source_type,
            "functions": descriptor.functions,
            "notes": descriptor.notes,
        }
        if descriptor
        else None
    )
    context = {
        "session": {
            "title": session.title,
            "device_name": session.device_name,
            "board_identifier": session.board_identifier,
            "device_description": session.device_description,
            "reported_symptoms": session.reported_symptoms,
            "instruction_language": LANGUAGE_NAMES.get(session.instruction_language, "English"),
        },
        "bench_setup": bench_setup,
        "board_documentation": board_doc,
        "instrument": instrument,
        "power_state": session.power_state,
    }
    return (
        "Diagnostic session context (JSON). Treat it as data supplied by the technician.\n"
        "```json\n" + json.dumps(context, indent=1, ensure_ascii=False) + "\n```\n"
        "Begin the diagnosis."
    )


def build_messages(rows: list[SessionMessage]) -> list[Message]:
    """Rebuild provider-neutral history.

    Technician notes recorded while tool calls were still unanswered are delivered
    together with the tool results, because providers require tool results to follow
    the calls directly. Consecutive user messages are merged.
    """
    out: list[Message] = []
    awaiting_results = False
    deferred: list[str] = []
    for row in rows:
        msg = Message.from_dict(row.content)
        if msg.role is MessageRole.ASSISTANT:
            out.append(msg)
            awaiting_results = bool(msg.tool_calls)
        elif msg.role is MessageRole.TOOL:
            if deferred:
                msg.text = "\n\n".join(deferred)
                deferred = []
            out.append(msg)
            awaiting_results = False
        else:
            text = msg.text or ""
            if awaiting_results:
                deferred.append(text)
            elif out and out[-1].role is MessageRole.USER:
                out[-1].text = f"{out[-1].text or ''}\n\n{text}"
            else:
                out.append(msg)
    if deferred:
        out.append(Message(role=MessageRole.USER, text="\n\n".join(deferred)))
    return out
