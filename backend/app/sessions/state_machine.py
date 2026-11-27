"""Deterministic session state machine.

The session status is the single source of truth for what the system is doing. Only
transitions listed in :data:`TRANSITIONS` are legal; anything else raises
:class:`InvalidTransitionError`. Model output can *request* actions, but it never sets
the status directly.
"""

from __future__ import annotations

from enum import StrEnum

from app.core.errors import ConflictError


class SessionStatus(StrEnum):
    CREATED = "CREATED"
    ANALYZING = "ANALYZING"
    WAITING_FOR_TECHNICIAN = "WAITING_FOR_TECHNICIAN"
    WAITING_FOR_MEASUREMENT = "WAITING_FOR_MEASUREMENT"
    EXECUTING_TOOL = "EXECUTING_TOOL"
    REVIEWING_RESULTS = "REVIEWING_RESULTS"
    PAUSED = "PAUSED"
    COMPLETED = "COMPLETED"
    INCONCLUSIVE = "INCONCLUSIVE"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class SessionStage(StrEnum):
    INTAKE = "intake"
    INVESTIGATION = "investigation"
    CONCLUSION = "conclusion"
    VERIFICATION = "verification"
    CLOSED = "closed"


S = SessionStatus

TERMINAL: frozenset[SessionStatus] = frozenset({S.COMPLETED, S.INCONCLUSIVE, S.CANCELLED})

#: Statuses in which the orchestrator may run (model calls / tool execution).
RUNNABLE: frozenset[SessionStatus] = frozenset({S.ANALYZING, S.EXECUTING_TOOL})

#: Statuses in which the session waits for a person.
WAITING: frozenset[SessionStatus] = frozenset(
    {S.WAITING_FOR_TECHNICIAN, S.WAITING_FOR_MEASUREMENT, S.REVIEWING_RESULTS}
)

_ALWAYS = {S.PAUSED, S.CANCELLED, S.FAILED}

TRANSITIONS: dict[SessionStatus, frozenset[SessionStatus]] = {
    S.CREATED: frozenset({S.ANALYZING, S.CANCELLED}),
    S.ANALYZING: frozenset({S.EXECUTING_TOOL, S.ANALYZING, *_ALWAYS}),
    S.EXECUTING_TOOL: frozenset(
        {
            S.ANALYZING,
            S.EXECUTING_TOOL,
            S.WAITING_FOR_TECHNICIAN,
            S.WAITING_FOR_MEASUREMENT,
            S.REVIEWING_RESULTS,
            S.COMPLETED,
            S.INCONCLUSIVE,
            *_ALWAYS,
        }
    ),
    S.WAITING_FOR_TECHNICIAN: frozenset({S.EXECUTING_TOOL, *_ALWAYS}),
    S.WAITING_FOR_MEASUREMENT: frozenset({S.EXECUTING_TOOL, *_ALWAYS}),
    # The technician's review answer is processed by the orchestrator (EXECUTING_TOOL),
    # which then finalises the session or continues the investigation.
    S.REVIEWING_RESULTS: frozenset({S.EXECUTING_TOOL, *_ALWAYS}),
    # Resuming restores the state implied by persisted data (pending request or run).
    S.PAUSED: frozenset(
        {
            S.ANALYZING,
            S.EXECUTING_TOOL,
            S.WAITING_FOR_TECHNICIAN,
            S.WAITING_FOR_MEASUREMENT,
            S.REVIEWING_RESULTS,
            S.CANCELLED,
        }
    ),
    S.FAILED: frozenset({S.ANALYZING, S.EXECUTING_TOOL, S.CANCELLED, S.PAUSED}),
    S.COMPLETED: frozenset(),
    S.INCONCLUSIVE: frozenset(),
    S.CANCELLED: frozenset(),
}


class InvalidTransitionError(ConflictError):
    code = "invalid_session_transition"


def can_transition(current: SessionStatus, target: SessionStatus) -> bool:
    return target in TRANSITIONS[current]


def assert_transition(current: str, target: SessionStatus) -> SessionStatus:
    cur = SessionStatus(current)
    if not can_transition(cur, target):
        raise InvalidTransitionError(
            f"Session cannot move from {cur.value} to {target.value}",
            details={"from": cur.value, "to": target.value},
        )
    return target
