import json

import pytest
from pydantic import ValidationError

from app.ai.tools import arguments as a
from app.ai.tools.framework import ToolAvailability
from app.ai.tools.registry import get_tool_registry
from app.sessions.state_machine import (
    InvalidTransitionError,
    SessionStatus,
    assert_transition,
    can_transition,
)
from fwc_instruments import MeasurementFunction

S = SessionStatus


def test_legal_and_illegal_transitions() -> None:
    assert can_transition(S.CREATED, S.ANALYZING)
    assert can_transition(S.ANALYZING, S.EXECUTING_TOOL)
    assert can_transition(S.EXECUTING_TOOL, S.WAITING_FOR_TECHNICIAN)
    assert can_transition(S.WAITING_FOR_TECHNICIAN, S.EXECUTING_TOOL)
    assert can_transition(S.REVIEWING_RESULTS, S.EXECUTING_TOOL)
    assert can_transition(S.EXECUTING_TOOL, S.COMPLETED)
    assert not can_transition(S.CREATED, S.COMPLETED)
    assert not can_transition(S.WAITING_FOR_TECHNICIAN, S.ANALYZING)
    for terminal in (S.COMPLETED, S.INCONCLUSIVE, S.CANCELLED):
        for target in S:
            assert not can_transition(terminal, target)
    with pytest.raises(InvalidTransitionError):
        assert_transition("COMPLETED", S.ANALYZING)


def test_every_status_can_be_cancelled_or_is_terminal() -> None:
    for status in S:
        if status in (S.COMPLETED, S.INCONCLUSIVE, S.CANCELLED):
            continue
        assert can_transition(status, S.CANCELLED), status


def _schema_keywords(node: object, found: set[str]) -> set[str]:
    """Collect JSON-Schema keywords, skipping property names inside 'properties'."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "properties" and isinstance(value, dict):
                for prop in value.values():
                    _schema_keywords(prop, found)
            else:
                found.add(key)
                _schema_keywords(value, found)
    elif isinstance(node, list):
        for item in node:
            _schema_keywords(item, found)
    return found


def test_tool_schemas_are_provider_safe() -> None:
    registry = get_tool_registry()
    for spec in registry.specs_for(frozenset(MeasurementFunction)):
        keywords = _schema_keywords(spec.parameters, set())
        for forbidden in ("$ref", "$defs", "anyOf", "allOf", "oneOf", "title", "default"):
            assert forbidden not in keywords, (spec.name, forbidden)
        assert spec.parameters["type"] == "object"
        json.dumps(spec.parameters)


def test_unavailable_tools_are_never_offered() -> None:
    registry = get_tool_registry()
    offered = {s.name for s in registry.specs_for(frozenset(MeasurementFunction))}
    for tool in registry.all():
        if tool.availability is ToolAvailability.UNAVAILABLE:
            assert tool.name not in offered
            assert tool.unavailable_reason
    assert "apply_test_signal" not in offered
    assert "capture_waveform" not in offered


def test_tools_follow_instrument_capabilities() -> None:
    registry = get_tool_registry()
    only_volts = {s.name for s in registry.specs_for(frozenset({MeasurementFunction.DC_VOLTAGE}))}
    assert "measure_voltage" in only_volts
    assert "measure_resistance" not in only_volts and "test_diode" not in only_volts


def test_every_definition_is_complete() -> None:
    for tool in get_tool_registry().all():
        d = tool.describe()
        for key in ("name", "description", "input_schema", "output_description",
                    "safety_prerequisites", "timeout_seconds", "error_handling", "audit"):
            assert key in d
    names = [t.name for t in get_tool_registry().all()]
    assert len(names) == len(set(names))


def test_argument_validation_rejects_bad_input() -> None:
    with pytest.raises(ValidationError):
        a.MeasurementArgs.model_validate(
            {"positive_probe": {"designator": "U1; rm -rf"}, "negative_probe": {"designator": "TP1"},
             "purpose": "test purpose"})
    with pytest.raises(ValidationError):  # unexpected field
        a.MeasurementArgs.model_validate(
            {"positive_probe": {"designator": "U1", "pin": "1"}, "negative_probe": {"designator": "TP1"},
             "purpose": "test purpose", "command": "format c:"})
    with pytest.raises(ValidationError):  # pin actions need DESIGNATOR.PIN
        a.TechnicianActionArgs.model_validate(
            {"action_kind": "isolate_pin", "instruction": "Lift the pin please", "target": "U1",
             "reason": "isolate"})
    with pytest.raises(ValidationError):  # confirmed fault needs a confirmed component
        a.DiagnosisArgs.model_validate(
            {"outcome": "fault_confirmed", "summary": "Something is broken", "root_cause": "x",
             "confidence": "high",
             "faulty_components": [{"designator": "U1", "failure_mode": "dead", "status": "suspected"}],
             "supporting_evidence": [{"statement": "measured", "basis": "observed"}]})
