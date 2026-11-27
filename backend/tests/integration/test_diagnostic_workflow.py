"""End-to-end diagnostic sessions through the HTTP API with the deterministic mock provider.

The expected outcomes below are test assertions kept separate from the simulator's
scenario definitions; neither the provider nor the API ever sees them.
"""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from app.api.services import AppServices
from tests.conftest import Actor
from tests.helpers import create_simulated_session, drive_to_end, wait

EXPECTED: dict[str, dict[str, Any]] = {
    "RB4-S01": {"status": "INCONCLUSIVE", "outcome": "no_fault_found", "component": None},
    "RB4-S02": {"status": "COMPLETED", "outcome": "fault_suspected", "component": "U1"},
    "RB4-S03": {"status": "INCONCLUSIVE", "outcome": "no_fault_found", "component": None},
    "RB4-S04": {"status": "COMPLETED", "outcome": "fault_confirmed", "component": "K1"},
    "RB4-S05": {"status": "COMPLETED", "outcome": "fault_confirmed", "component": "F1"},
    "RB4-S06": {"status": "COMPLETED", "outcome": "fault_confirmed", "component": "C7"},
    "RB4-S07": {"status": "COMPLETED", "outcome": "fault_suspected", "component": "U2"},
    "RB4-S08": {"status": "COMPLETED", "outcome": "fault_suspected", "component": "U3"},
}


@pytest.mark.parametrize("scenario_id", sorted(EXPECTED))
async def test_full_simulated_session(
    scenario_id: str,
    client: httpx.AsyncClient,
    services: AppServices,
    technician: Actor,
    mock_model: dict[str, Any],
) -> None:
    created = await create_simulated_session(client, technician.headers, scenario_id)
    sid = created["id"]
    assert created["status"] == "CREATED" and created["is_simulated"]
    started = await client.post(f"/sessions/{sid}/start", headers=technician.headers)
    assert started.status_code == 200, started.text

    detail = await drive_to_end(client, services, technician.headers, sid)
    expected = EXPECTED[scenario_id]
    session = detail["session"]
    assert session["status"] == expected["status"], session["status_reason"]
    diagnosis = detail["diagnosis"]
    assert diagnosis["outcome"] == expected["outcome"]
    assert diagnosis["generated_by"] == "model"
    components = [c["designator"] for c in diagnosis["faulty_components"]]
    if expected["component"]:
        assert expected["component"] in components
    else:
        assert components == []

    measurements = (await client.get(f"/sessions/{sid}/measurements", headers=technician.headers)).json()
    assert measurements and all(m["source_type"] == "simulated" for m in measurements)
    # Every resistance-type reading was taken on a de-energised board.
    for m in measurements:
        if m["measurement_type"] != "dc_voltage":
            assert m["power_state"] == "de_energized"

    events = (await client.get(f"/sessions/{sid}/events", headers=technician.headers)).json()
    sequences = [e["sequence"] for e in events]
    assert sequences == sorted(sequences) and len(set(sequences)) == len(sequences)
    types = {e["event_type"] for e in events}
    assert {"session.started", "model.tool_calls", "measurement.recorded",
            "diagnosis.submitted", "report.generated"} <= types

    report = (await client.get(f"/sessions/{sid}/report", headers=technician.headers)).json()
    content = report["content"]
    assert content["instruments"]["contains_simulated_data"] is True
    assert content["diagnosis"]["outcome"] == expected["outcome"]
    assert "simulator_scenario_id" not in str(content["ai_model"])
    markdown = await client.get(f"/sessions/{sid}/report/export?format=markdown", headers=technician.headers)
    assert "SIMULATED" in markdown.text and "Diagnosis (model-generated)" in markdown.text


async def test_model_context_never_contains_hidden_fault(
    client: httpx.AsyncClient, services: AppServices, technician: Actor, mock_model: dict[str, Any]
) -> None:
    from sqlalchemy import select

    from app.sessions.models import SessionMessage

    created = await create_simulated_session(client, technician.headers, "RB4-S06")
    await client.post(f"/sessions/{created['id']}/start", headers=technician.headers)
    await drive_to_end(client, services, technician.headers, created["id"])
    async with services.session_factory() as db:
        rows = list(await db.scalars(select(SessionMessage)))
    text = " ".join(str(r.content) for r in rows)
    for leak in ("RB4-S06", "shorted_capacitors", "FaultSpec", "faults"):
        assert leak not in text


async def test_reopen_completed_session_and_reports_list(
    client: httpx.AsyncClient, services: AppServices, technician: Actor, mock_model: dict[str, Any]
) -> None:
    created = await create_simulated_session(client, technician.headers, "RB4-S04")
    sid = created["id"]
    await client.post(f"/sessions/{sid}/start", headers=technician.headers)
    await drive_to_end(client, services, technician.headers, sid)
    reopened = (await client.get(f"/sessions/{sid}", headers=technician.headers)).json()
    assert reopened["session"]["status"] == "COMPLETED"
    assert reopened["hypotheses"] and reopened["repairs"]
    reports = (await client.get("/reports", headers=technician.headers)).json()
    assert reports[0]["session_id"] == sid and reports[0]["contains_simulated_data"]
    regenerated = await client.post(f"/sessions/{sid}/report", headers=technician.headers)
    assert regenerated.json()["version"] == 2
    archived = await client.post(f"/sessions/{sid}/archive", headers=technician.headers)
    assert archived.json()["archived_at"] is not None
    active = (await client.get("/sessions", headers=technician.headers)).json()
    assert sid not in {s["id"] for s in active}
    archived_list = (await client.get("/sessions?scope=archived", headers=technician.headers)).json()
    assert sid in {s["id"] for s in archived_list}
    await wait(services, sid)
