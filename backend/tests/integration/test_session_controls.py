"""Safety enforcement, manual entry, lifecycle controls, recovery and isolation."""

from __future__ import annotations

import uuid
from typing import Any

import httpx
import pytest

from app.ai.providers.base import (
    AIProvider,
    ConnectionTestResult,
    GenerationRequest,
    GenerationResponse,
    MessageRole,
    ProviderCapability,
    ToolCall,
    Usage,
)
from app.api.services import AppServices
from tests.conftest import TECH_PASSWORD, Actor
from tests.helpers import create_simulated_session, get_detail, wait

_PROBES = {"positive_probe": {"designator": "TP2"}, "negative_probe": {"designator": "TP1"}}


class ScriptedProvider(AIProvider):
    """Returns pre-defined tool calls turn by turn; records what it was sent."""

    kind = "mock"

    def __init__(self, script: list[list[tuple[str, dict[str, Any]]]]) -> None:
        self.script = script
        self.requests: list[GenerationRequest] = []

    def capabilities(self) -> frozenset[ProviderCapability]:
        return frozenset({ProviderCapability.TOOL_CALLING})

    async def generate(self, request: GenerationRequest) -> GenerationResponse:
        self.requests.append(request)
        turn = sum(1 for m in request.messages if m.role is MessageRole.ASSISTANT)
        calls = self.script[turn] if turn < len(self.script) else []
        return GenerationResponse(
            text=None if calls else "Nothing further.",
            tool_calls=[ToolCall(f"s{turn}_{i}", n, a) for i, (n, a) in enumerate(calls)],
            usage=Usage(10, 5, 15),
        )

    async def test_connection(self, model: str, *, generate: bool = False) -> ConnectionTestResult:
        return ConnectionTestResult(True, "scripted")


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch) -> list[ScriptedProvider]:
    holder: list[ScriptedProvider] = []

    def install(steps: list[list[tuple[str, dict[str, Any]]]]) -> ScriptedProvider:
        provider = ScriptedProvider(steps)
        holder.append(provider)
        monkeypatch.setattr("app.ai.model_management.service.create_provider",
                            lambda kind, api_key, timeout_seconds: provider)
        return provider

    holder.append(install)  # type: ignore[arg-type]
    return holder


def _measure(tool: str, purpose: str = "Check the rail") -> tuple[str, dict[str, Any]]:
    return tool, {**_PROBES, "purpose": purpose}


async def _respond(client: httpx.AsyncClient, headers: dict[str, str], sid: str, rid: str,
                   body: dict[str, Any]) -> httpx.Response:
    return await client.post(f"/sessions/{sid}/requests/{rid}/respond", headers=headers, json=body)


async def test_resistance_rejected_until_power_disconnected(
    client: httpx.AsyncClient, services: AppServices, technician: Actor,
    mock_model: dict[str, Any], script: list[Any],
) -> None:
    provider = script[0]([
        [_measure("measure_resistance")],
        [("request_technician_action", {"action_kind": "disconnect_power",
                                        "instruction": "Unplug the supply from J1",
                                        "reason": "Ohms needs no power"})],
        [_measure("measure_resistance")],
    ])
    s = await create_simulated_session(client, technician.headers, "RB4-S05")
    await client.post(f"/sessions/{s['id']}/start", headers=technician.headers)
    await wait(services, s["id"])
    detail = await get_detail(client, technician.headers, s["id"])
    req = detail["pending_request"]
    assert req["kind"] == "technician_action"  # the resistance call was rejected, not executed
    invocations = (await client.get(f"/sessions/{s['id']}/tool-invocations", headers=technician.headers)).json()
    assert invocations[0]["status"] == "rejected"
    assert invocations[0]["result"]["rule"] == "circuit_de_energized"
    # The model received the rejection as an error result.
    tool_msg = next(m for m in provider.requests[1].messages if m.role is MessageRole.TOOL)
    assert tool_msg.tool_results[0].is_error

    assert (await _respond(client, technician.headers, s["id"], req["id"], {"action": "confirm"})).status_code == 200
    duplicate = await _respond(client, technician.headers, s["id"], req["id"], {"action": "confirm"})
    assert duplicate.status_code == 409  # a physical action can only be confirmed once
    await wait(services, s["id"])
    detail = await get_detail(client, technician.headers, s["id"])
    assert detail["session"]["power_state"] == "de_energized"
    assert detail["pending_request"]["kind"] == "probe_placement"
    assert detail["pending_request"]["details"]["requires_de_energized"] is True


async def test_unknown_probe_and_duplicate_measurement_rejected(
    client: httpx.AsyncClient, services: AppServices, technician: Actor,
    mock_model: dict[str, Any], script: list[Any],
) -> None:
    script[0]([
        [("measure_voltage", {"positive_probe": {"designator": "U9", "pin": "1"},
                              "negative_probe": {"designator": "TP1"}, "purpose": "bad probe"})],
        [_measure("measure_voltage")],
        [_measure("measure_voltage")],
    ])
    s = await create_simulated_session(client, technician.headers, "RB4-S01")
    await client.post(f"/sessions/{s['id']}/start", headers=technician.headers)
    await wait(services, s["id"])
    req = (await get_detail(client, technician.headers, s["id"]))["pending_request"]
    await _respond(client, technician.headers, s["id"], req["id"], {"action": "confirm"})
    await wait(services, s["id"])
    invs = (await client.get(f"/sessions/{s['id']}/tool-invocations", headers=technician.headers)).json()
    assert invs[0]["result"]["rule"] == "probe_location_valid"
    assert invs[1]["result"]["status"] == "completed"
    assert invs[2]["result"]["rule"] == "no_unjustified_repeat"


async def test_manual_measurement_entry(
    client: httpx.AsyncClient, services: AppServices, technician: Actor,
    mock_model: dict[str, Any], script: list[Any],
) -> None:
    provider = script[0]([[_measure("measure_voltage")], []])
    resp = await client.post("/sessions", headers=technician.headers, json={
        "title": "Customer amplifier", "device_name": "Audio amplifier PCB",
        "reported_symptoms": "No output on the left channel", "instrument_mode": "manual"})
    sid = resp.json()["id"]
    assert resp.json()["instrument_id"] == "manual-entry"
    await client.post(f"/sessions/{sid}/start", headers=technician.headers)
    await wait(services, sid)
    detail = await get_detail(client, technician.headers, sid)
    assert detail["session"]["status"] == "WAITING_FOR_MEASUREMENT"
    req = detail["pending_request"]
    assert req["kind"] == "manual_measurement" and "mV" in req["details"]["accepted_units"]
    bad = await _respond(client, technician.headers, sid, req["id"],
                         {"action": "submit", "value": 12.1, "unit": "ohm"})
    assert bad.status_code == 422
    ok = await _respond(client, technician.headers, sid, req["id"],
                        {"action": "submit", "value": 11870, "unit": "mV"})
    assert ok.status_code == 200
    await wait(services, sid)
    m = (await client.get(f"/sessions/{sid}/measurements", headers=technician.headers)).json()[0]
    assert m["source_type"] == "manual_entry" and m["value"] == pytest.approx(11.87)
    assert m["display_value"] == "11870 mV" and m["unit"] == "V"
    result = next(msg for msg in provider.requests[-1].messages if msg.role is MessageRole.TOOL)
    assert result.tool_results[0].content["source_type"] == "manual_entry"


async def test_pause_resume_cancel_and_notes(
    client: httpx.AsyncClient, services: AppServices, technician: Actor,
    mock_model: dict[str, Any], script: list[Any],
) -> None:
    provider = script[0]([[_measure("measure_voltage")], [_measure("measure_voltage", "repeat")]])
    s = await create_simulated_session(client, technician.headers, "RB4-S01")
    sid = s["id"]
    await client.post(f"/sessions/{sid}/start", headers=technician.headers)
    await wait(services, sid)
    paused = await client.post(f"/sessions/{sid}/pause", headers=technician.headers)
    assert paused.json()["status"] == "PAUSED"
    req = (await get_detail(client, technician.headers, sid))["pending_request"]
    blocked = await _respond(client, technician.headers, sid, req["id"], {"action": "confirm"})
    assert blocked.status_code == 409
    note = await client.post(f"/sessions/{sid}/notes", headers=technician.headers,
                             json={"text": "The probe tip is worn"})
    assert note.status_code == 201
    resumed = await client.post(f"/sessions/{sid}/resume", headers=technician.headers)
    assert resumed.json()["status"] == "WAITING_FOR_TECHNICIAN"
    await _respond(client, technician.headers, sid, req["id"], {"action": "confirm"})
    await wait(services, sid)
    # The note was delivered together with the tool result.
    tool_msg = next(m for m in provider.requests[-1].messages if m.role is MessageRole.TOOL)
    assert "probe tip is worn" in (tool_msg.text or "")
    cancelled = await client.post(f"/sessions/{sid}/cancel", headers=technician.headers)
    assert cancelled.json()["status"] == "CANCELLED"
    assert (await client.post(f"/sessions/{sid}/resume", headers=technician.headers)).status_code == 409
    requests = (await client.get(f"/sessions/{sid}/requests", headers=technician.headers)).json()
    assert all(r["status"] != "pending" for r in requests)


async def test_recovery_after_restart(
    client: httpx.AsyncClient, services: AppServices, technician: Actor, mock_model: dict[str, Any]
) -> None:
    from app.sessions.models import DiagnosticSession
    from app.sessions.service import recover_interrupted_sessions

    s = await create_simulated_session(client, technician.headers, "RB4-S04")
    sid = s["id"]
    await client.post(f"/sessions/{sid}/start", headers=technician.headers)
    await wait(services, sid)
    async with services.session_factory() as db:  # simulate a crash mid-analysis
        row = await db.get(DiagnosticSession, uuid.UUID(sid))
        assert row is not None
        row.status = "ANALYZING"
        await db.commit()
    assert await recover_interrupted_sessions(services) == 1
    detail = await get_detail(client, technician.headers, sid)
    assert detail["session"]["status"] == "PAUSED"
    assert "restart" in detail["session"]["status_reason"]
    resumed = await client.post(f"/sessions/{sid}/resume", headers=technician.headers)
    assert resumed.json()["status"] == "WAITING_FOR_TECHNICIAN"  # pending request restored
    assert (await get_detail(client, technician.headers, sid))["pending_request"] is not None


async def test_turn_budget_pauses_session(
    client: httpx.AsyncClient, services: AppServices, admin: Actor, technician: Actor,
    mock_model: dict[str, Any], script: list[Any],
) -> None:
    policy = (await client.get("/admin/policy", headers=admin.headers)).json()
    policy["max_model_turns_per_session"] = 1
    await client.put("/admin/policy", headers=admin.headers, json=policy)
    script[0]([[("get_instrument_capabilities", {})], [("get_instrument_capabilities", {})]])
    s = await create_simulated_session(client, technician.headers, "RB4-S01")
    await client.post(f"/sessions/{s['id']}/start", headers=technician.headers)
    await wait(services, s["id"])
    detail = await get_detail(client, technician.headers, s["id"])
    assert detail["session"]["status"] == "PAUSED"
    assert "budget" in detail["session"]["status_reason"].lower()


async def test_provider_failure_marks_session_failed(
    client: httpx.AsyncClient, services: AppServices, technician: Actor,
    mock_model: dict[str, Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.ai.providers.base import ProviderError, ProviderErrorKind

    class Broken(ScriptedProvider):
        async def generate(self, request: GenerationRequest) -> GenerationResponse:
            raise ProviderError(ProviderErrorKind.AUTHENTICATION, "API key not valid")

    monkeypatch.setattr("app.ai.model_management.service.create_provider",
                        lambda kind, api_key, timeout_seconds: Broken([]))
    s = await create_simulated_session(client, technician.headers, "RB4-S01")
    await client.post(f"/sessions/{s['id']}/start", headers=technician.headers)
    await wait(services, s["id"])
    detail = await get_detail(client, technician.headers, s["id"])
    assert detail["session"]["status"] == "FAILED"
    assert "authentication" in detail["session"]["status_reason"]
    calls = (await client.get("/admin/provider-calls?errors_only=true",
                              headers=technician.headers))
    assert calls.status_code == 403  # technicians cannot read provider logs


async def test_sessions_are_isolated_between_technicians(
    client: httpx.AsyncClient, services: AppServices, admin: Actor, technician: Actor,
    mock_model: dict[str, Any],
) -> None:
    s = await create_simulated_session(client, technician.headers, "RB4-S01")
    await client.post("/admin/users", headers=admin.headers, json={
        "username": "other", "display_name": "Other", "password": TECH_PASSWORD, "role": "technician"})
    login = await client.post("/auth/login", json={"username": "other", "password": TECH_PASSWORD})
    other = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert (await client.get(f"/sessions/{s['id']}", headers=other)).status_code == 404
    assert (await client.post(f"/sessions/{s['id']}/start", headers=other)).status_code == 404
    assert s["id"] not in {x["id"] for x in (await client.get("/sessions", headers=other)).json()}
    assert (await client.get(f"/sessions/{s['id']}", headers=admin.headers)).status_code == 200


async def test_session_requires_configured_model(client: httpx.AsyncClient, technician: Actor) -> None:
    resp = await client.post("/sessions", headers=technician.headers, json={
        "title": "No model", "device_name": "Board", "reported_symptoms": "Dead board",
        "instrument_mode": "manual"})
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "no_model_configured"
