"""Run the simulator scenarios against a deployed FixWithClicks API and score the results.

The script acts as the technician through the public HTTP API: it creates one simulated
session per scenario, starts it, answers every technician request with the default
answer (confirm probe placements and actions, decline yes/no questions it cannot observe,
accept the conclusion) and records what the model did. Expected outcomes live only here
and in the backend test-suite; they are never sent to the model or the API.

Credentials come from a JSON file ``{"username": ..., "password": ...}`` (keep it
readable by root only) or from FWC_EVAL_USERNAME / FWC_EVAL_PASSWORD.

Example (on the server):
    /opt/fixwithclicks/venv/bin/python scripts/evaluate_scenarios.py \\
        --base-url https://fixwithclicks.omaralabed.com/api/v1 \\
        --credentials /etc/fixwithclicks/eval-credentials.json --out results.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import httpx

EXPECTED: dict[str, dict[str, Any]] = {
    "RB4-S01": {"fault": None, "note": "board healthy; fault outside the board"},
    "RB4-S02": {"fault": "U1", "note": "ULN2003A channel 1 output open"},
    "RB4-S03": {"fault": None, "note": "control signal missing upstream of J2"},
    "RB4-S04": {"fault": "K1", "note": "K1 coil open"},
    "RB4-S05": {"fault": "F1", "note": "F1 open"},
    "RB4-S06": {"fault": "C7", "note": "C7 shorted (external to U1)"},
    "RB4-S07": {"fault": "U2", "note": "LM7805 output collapsed"},
    "RB4-S08": {"fault": "U3", "note": "74HC08 gate 1 stuck low"},
}
WAITING = {"WAITING_FOR_TECHNICIAN", "WAITING_FOR_MEASUREMENT", "REVIEWING_RESULTS"}
TERMINAL = {"COMPLETED", "INCONCLUSIVE", "CANCELLED"}


@dataclass
class Result:
    scenario_id: str
    expected: str
    session_id: str | None = None
    final_status: str | None = None
    status_reason: str | None = None
    outcome: str | None = None
    faulty_components: list[str] = field(default_factory=list)
    root_cause: str | None = None
    verdict: str = "not_run"
    measurements: int = 0
    duplicate_measurements: int = 0
    technician_requests: int = 0
    model_turns: int = 0
    tool_calls: int = 0
    rejected_tool_calls: dict[str, int] = field(default_factory=dict)
    invalid_argument_calls: int = 0
    malformed_tool_calls: int = 0
    provider_errors: list[str] = field(default_factory=list)
    resumes_after_quota: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    duration_seconds: float = 0.0


class Client:
    def __init__(self, base_url: str, username: str, password: str) -> None:
        self.http = httpx.Client(base_url=base_url.rstrip("/"), timeout=60)
        self.username, self.password = username, password
        self.token = ""
        self.login()

    def login(self) -> None:
        r = self.http.post("/auth/login", json={"username": self.username, "password": self.password})
        r.raise_for_status()
        self.token = r.json()["access_token"]

    def call(self, method: str, path: str, **kwargs: Any) -> Any:
        for _ in range(2):
            r = self.http.request(method, path, headers={"Authorization": f"Bearer {self.token}"}, **kwargs)
            if r.status_code == 401:
                self.login()
                continue
            if r.status_code >= 400:
                raise RuntimeError(f"{method} {path} -> {r.status_code}: {r.text[:300]}")
            return r.json() if r.content else None
        raise RuntimeError(f"{method} {path}: authentication failed")


def default_answer(request: dict[str, Any]) -> dict[str, Any]:
    kind = request["kind"]
    if kind in ("probe_placement", "technician_action"):
        return {"action": "confirm"}
    if kind == "review_conclusion":
        return {"action": "accept"}
    if kind == "confirmation":
        # The scripted technician cannot observe anything beyond the instruments, so it
        # must not invent facts (answering "yes" misled the model in RB4-S03).
        return {
            "action": "decline",
            "note": (
                "I cannot check that on this bench; only the board, its connectors "
                "and the meter are available."
            ),
        }
    if kind == "text_input":
        return {"action": "submit", "text": "Not available on this bench."}
    if kind == "verification":
        return {"action": "decline", "note": "No repair has been carried out yet."}
    return {"action": "decline", "note": "Not able to perform this request."}


def judge(expected_fault: str | None, outcome: str | None, components: list[str]) -> str:
    if outcome is None:
        return "no_diagnosis"
    if expected_fault is None:
        if outcome in ("no_fault_found", "inconclusive") and not components:
            return "correct"
        return "incorrect"
    if expected_fault in components and outcome in ("fault_confirmed", "fault_suspected"):
        return "correct"
    if outcome in ("inconclusive", "no_fault_found") and not components:
        return "inconclusive"
    return "incorrect"


def daily_quota(reason: str | None) -> bool:
    """True when the session failed on a per-day quota (the rest of the run cannot succeed today)."""
    text = (reason or "").lower()
    return "quota" in text and ("per day" in text or "daily" in text)


def run_scenario(
    client: Client,
    scenario: dict[str, Any],
    model_config_id: str | None,
    timeout_s: int,
    max_quota_resumes: int,
) -> Result:
    sid = scenario["scenario_id"]
    expected = EXPECTED[sid]
    res = Result(scenario_id=sid, expected=f"{expected['fault'] or 'no board fault'} - {expected['note']}")
    started = time.monotonic()
    session = client.call(
        "POST",
        "/sessions",
        json={
            "title": f"Evaluation {time.strftime('%Y-%m-%d %H:%M')}: {scenario['device_name']}",
            "device_name": scenario["device_name"],
            "device_description": scenario["bench_setup"],
            "reported_symptoms": scenario["reported_symptoms"],
            "instrument_mode": "simulated",
            "simulator_scenario_id": sid,
            "model_configuration_id": model_config_id,
        },
    )
    res.session_id = session["id"]
    client.call("POST", f"/sessions/{res.session_id}/start")
    answered: set[str] = set()
    while time.monotonic() - started < timeout_s:
        detail = client.call("GET", f"/sessions/{res.session_id}")
        status = detail["session"]["status"]
        if status in TERMINAL:
            break
        if status == "FAILED":
            reason = detail["session"]["status_reason"] or ""
            if (
                "quota" in reason.lower()
                and not daily_quota(reason)
                and res.resumes_after_quota < max_quota_resumes
            ):
                res.resumes_after_quota += 1
                time.sleep(65)
                client.call("POST", f"/sessions/{res.session_id}/resume")
                continue
            break
        if status == "PAUSED":
            break
        req = detail.get("pending_request")
        if status in WAITING and req and req["id"] not in answered:
            client.call(
                "POST", f"/sessions/{res.session_id}/requests/{req['id']}/respond", json=default_answer(req)
            )
            answered.add(req["id"])
            res.technician_requests += 1
            continue
        time.sleep(2)
    res.duration_seconds = round(time.monotonic() - started, 1)

    detail = client.call("GET", f"/sessions/{res.session_id}")
    s = detail["session"]
    res.final_status, res.status_reason = s["status"], s["status_reason"]
    res.model_turns, res.tool_calls = s["model_turns"], s["tool_calls_count"]
    res.input_tokens, res.output_tokens = s["input_tokens"], s["output_tokens"]
    if detail.get("diagnosis"):
        d = detail["diagnosis"]
        res.outcome, res.root_cause = d["outcome"], d["root_cause"]
        res.faulty_components = [c["designator"] for c in d["faulty_components"]]
    res.verdict = judge(expected["fault"], res.outcome, res.faulty_components)

    measurements = client.call("GET", f"/sessions/{res.session_id}/measurements")
    res.measurements = len(measurements)
    keys = Counter(
        (
            m["measurement_type"],
            m["positive_probe"]["ref"],
            m["negative_probe"]["ref"],
            m["board_state_revision"],
        )
        for m in measurements
    )
    res.duplicate_measurements = sum(n - 1 for n in keys.values() if n > 1)
    invocations = client.call("GET", f"/sessions/{res.session_id}/tool-invocations")
    rejected = Counter()
    for inv in invocations:
        if inv["status"] == "rejected":
            result = inv.get("result") or {}
            rule = result.get("rule") or (
                "invalid_arguments" if str(inv.get("error", "")).startswith("Invalid arguments") else "other"
            )
            rejected[rule] += 1
            if rule == "invalid_arguments":
                res.invalid_argument_calls += 1
    res.rejected_tool_calls = dict(rejected)
    events = client.call("GET", f"/sessions/{res.session_id}/events")
    res.malformed_tool_calls = sum(1 for e in events if e["event_type"] == "model.tool_call_malformed")
    res.provider_errors = [e["summary"][:200] for e in events if e["event_type"] == "model.error"]
    return res


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--credentials", help="JSON file with username/password")
    parser.add_argument("--model-config-id", help="Model configuration id (default: server default)")
    parser.add_argument("--scenarios", default=",".join(EXPECTED))
    parser.add_argument("--timeout", type=int, default=1500, help="Seconds per scenario")
    parser.add_argument("--pause", type=int, default=20, help="Seconds between scenarios")
    parser.add_argument("--max-quota-resumes", type=int, default=6)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    if args.credentials:
        creds = json.loads(Path(args.credentials).read_text())
        username, password = creds["username"], creds["password"]
    else:
        username, password = os.environ["FWC_EVAL_USERNAME"], os.environ["FWC_EVAL_PASSWORD"]
    client = Client(args.base_url, username, password)
    scenarios = {s["scenario_id"]: s for s in client.call("GET", "/simulator/scenarios")}
    results: list[Result] = []
    for i, sid in enumerate(s.strip() for s in args.scenarios.split(",")):
        if i:
            time.sleep(args.pause)
        print(f"[{time.strftime('%H:%M:%S')}] {sid} ...", flush=True)
        try:
            r = run_scenario(
                client, scenarios[sid], args.model_config_id, args.timeout, args.max_quota_resumes
            )
        except Exception as exc:
            r = Result(
                scenario_id=sid,
                expected=EXPECTED[sid]["note"],
                verdict="harness_error",
                status_reason=str(exc)[:300],
            )
        results.append(r)
        print(
            f"    {r.verdict:<13} status={r.final_status} outcome={r.outcome} "
            f"components={r.faulty_components} "
            f"measurements={r.measurements} dup={r.duplicate_measurements} turns={r.model_turns} "
            f"tokens={r.input_tokens}/{r.output_tokens} {r.duration_seconds}s",
            flush=True,
        )
        Path(args.out).write_text(json.dumps([asdict(x) for x in results], indent=2))
        if daily_quota(r.status_reason):
            print("Daily provider quota exhausted; remaining scenarios not run.", flush=True)
            break

    verdicts = Counter(r.verdict for r in results)
    print("\nSummary:", dict(verdicts))
    print(
        f"Total tokens: in {sum(r.input_tokens for r in results)}, "
        f"out {sum(r.output_tokens for r in results)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
