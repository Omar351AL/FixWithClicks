"""Post-deployment checks against a running FixWithClicks API (no secrets printed).

Checks health/readiness, administrator and technician sign-in, role enforcement,
refresh-token rotation and reuse rejection, CORS for the desktop origin, and that
production does not expose interactive API docs.

Usage (on the server, credentials file readable by root only):
    /opt/fixwithclicks/venv/bin/python scripts/verify_deployment.py \\
        --base-url https://fixwithclicks.omaralabed.com/api/v1 \\
        --credentials /etc/fixwithclicks/eval-credentials.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import httpx

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" - {detail}" if detail else ""))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--credentials", required=True)
    args = parser.parse_args()
    creds = json.loads(Path(args.credentials).read_text())
    base = args.base_url.rstrip("/")
    http = httpx.Client(base_url=base, timeout=30)

    r = http.get("/health")
    check("health", r.status_code == 200 and r.json().get("status") == "ok")
    r = http.get("/health/ready")
    check("database readiness", r.status_code == 200 and r.json().get("database") == "ok")
    root = base.rsplit("/api/", 1)[0]
    check("no public website", httpx.get(root + "/", timeout=30).status_code == 404)
    check("API docs disabled", httpx.get(root + "/docs", timeout=30).status_code == 404)
    r = http.options(
        "/auth/login", headers={"Origin": "http://tauri.localhost", "Access-Control-Request-Method": "POST"}
    )
    check(
        "CORS allows desktop origin", r.headers.get("access-control-allow-origin") == "http://tauri.localhost"
    )
    r = http.options(
        "/auth/login", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"}
    )
    check("CORS refuses other origins", r.headers.get("access-control-allow-origin") is None)

    tokens = {}
    for role in ("administrator", "technician"):
        r = http.post("/auth/login", json=creds[role])
        ok = r.status_code == 200 and r.json()["user"]["role"] == role
        check(f"{role} sign-in", ok)
        if ok:
            tokens[role] = r.json()
    bad = http.post(
        "/auth/login", json={"username": creds["technician"]["username"], "password": "wrong-password-x"}
    )
    check("wrong password rejected", bad.status_code == 401)
    if len(tokens) < 2:
        return 1

    def auth(role: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {tokens[role]['access_token']}"}

    check(
        "technician /auth/me", http.get("/auth/me", headers=auth("technician")).json()["role"] == "technician"
    )
    check(
        "technician blocked from admin API",
        http.get("/admin/users", headers=auth("technician")).status_code == 403,
    )
    check(
        "technician blocked from model management",
        http.get("/admin/model-configurations", headers=auth("technician")).status_code == 403,
    )
    check(
        "administrator can list users",
        http.get("/admin/users", headers=auth("administrator")).status_code == 200,
    )
    r = http.get("/admin/model-configurations", headers=auth("administrator"))
    check("administrator can read model configurations", r.status_code == 200)
    leaked = [c for c in r.json() if "api_key" in c and c.get("api_key")]
    check("no API keys in responses", not leaked)
    check("unauthenticated request rejected", http.get("/sessions").status_code == 401)

    old = tokens["technician"]["refresh_token"]
    r = http.post("/auth/refresh", json={"refresh_token": old})
    check("refresh token rotation", r.status_code == 200 and r.json()["refresh_token"] != old)
    if r.status_code == 200:
        new = r.json()["refresh_token"]
        check(
            "rotated refresh token cannot be reused",
            http.post("/auth/refresh", json={"refresh_token": old}).status_code == 401,
        )
        # Reuse revokes the family by design; sign in again to leave the account usable.
        check(
            "family revoked after reuse",
            http.post("/auth/refresh", json={"refresh_token": new}).status_code == 401,
        )
    status = http.get("/system/status", headers=auth("administrator"))
    if status.status_code == 401:
        status = http.get(
            "/system/status",
            headers={
                "Authorization": "Bearer "
                + http.post("/auth/login", json=creds["administrator"]).json()["access_token"]
            },
        )
    check(
        "system status",
        status.status_code == 200 and status.json()["credential_encryption"] == "configured",
        f"environment={status.json().get('environment')}",
    )
    failed = [n for n, ok, _ in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
