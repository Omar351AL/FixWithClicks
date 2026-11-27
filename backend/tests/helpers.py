"""Test helpers that act as the technician in the desktop app."""

from __future__ import annotations

import uuid
from typing import Any

import httpx

from app.api.services import AppServices

TERMINAL = {"COMPLETED", "INCONCLUSIVE", "CANCELLED"}


async def create_simulated_session(
    client: httpx.AsyncClient, headers: dict[str, str], scenario_id: str, **overrides: Any
) -> dict[str, Any]:
    scenarios = (await client.get("/simulator/scenarios", headers=headers)).json()
    scenario = next(s for s in scenarios if s["scenario_id"] == scenario_id)
    body = {
        "title": f"Bench test: {scenario['device_name']}",
        "device_name": scenario["device_name"],
        "device_description": scenario["bench_setup"],
        "reported_symptoms": scenario["reported_symptoms"],
        "instrument_mode": "simulated",
        "simulator_scenario_id": scenario_id,
        **overrides,
    }
    resp = await client.post("/sessions", headers=headers, json=body)
    assert resp.status_code == 201, resp.text
    data: dict[str, Any] = resp.json()
    return data


async def wait(services: AppServices, session_id: str) -> None:
    await services.runner.wait_idle(uuid.UUID(session_id), timeout=60)


async def get_detail(client: httpx.AsyncClient, headers: dict[str, str], session_id: str) -> dict[str, Any]:
    resp = await client.get(f"/sessions/{session_id}", headers=headers)
    assert resp.status_code == 200, resp.text
    data: dict[str, Any] = resp.json()
    return data


def default_answer(request: dict[str, Any]) -> dict[str, Any]:
    kind = request["kind"]
    if kind in ("probe_placement", "technician_action"):
        return {"action": "confirm"}
    if kind == "review_conclusion":
        return {"action": "accept"}
    if kind == "confirmation":
        return {"action": "answer", "answer": True}
    if kind == "text_input":
        return {"action": "submit", "text": "Not known"}
    if kind == "verification":
        return {"action": "submit", "result": "pass"}
    raise AssertionError(f"No default answer for {kind}")


async def drive_to_end(
    client: httpx.AsyncClient,
    services: AppServices,
    headers: dict[str, str],
    session_id: str,
    *,
    max_steps: int = 80,
) -> dict[str, Any]:
    """Answer every technician request with the default answer until the session closes."""
    for _ in range(max_steps):
        await wait(services, session_id)
        detail = await get_detail(client, headers, session_id)
        status = detail["session"]["status"]
        if status in TERMINAL:
            return detail
        request = detail["pending_request"]
        assert request is not None, f"Session stuck in {status}: {detail['session']['status_reason']}"
        resp = await client.post(
            f"/sessions/{session_id}/requests/{request['id']}/respond",
            headers=headers, json=default_answer(request),
        )
        assert resp.status_code == 200, resp.text
    raise AssertionError("Session did not finish within the step limit")
