import httpx

from app.api.services import AppServices
from tests.conftest import ADMIN_PASSWORD, TECH_PASSWORD, Actor


async def test_setup_status_reports_missing_admin(client: httpx.AsyncClient) -> None:
    resp = await client.get("/setup/status")
    assert resp.json()["administrator_exists"] is False
    assert "fwc-admin create-admin" in resp.json()["bootstrap_instructions"]


async def test_login_me_and_generic_failure(client: httpx.AsyncClient, admin: Actor) -> None:
    assert (await client.get("/setup/status")).json()["administrator_exists"] is True
    me = await client.get("/auth/me", headers=admin.headers)
    assert me.json()["role"] == "administrator"
    bad = await client.post("/auth/login", json={"username": "admin", "password": "wrong-password"})
    unknown = await client.post("/auth/login", json={"username": "nobody", "password": "wrong-password"})
    assert bad.status_code == unknown.status_code == 401
    assert bad.json()["error"]["message"] == unknown.json()["error"]["message"]


async def test_unauthenticated_and_invalid_tokens(client: httpx.AsyncClient) -> None:
    assert (await client.get("/sessions")).status_code == 401
    resp = await client.get("/sessions", headers={"Authorization": "Bearer not-a-token"})
    assert resp.status_code == 401


async def test_login_rate_limit(client: httpx.AsyncClient, admin: Actor) -> None:
    for _ in range(3):
        await client.post("/auth/login", json={"username": "admin", "password": "wrong-password"})
    limited = await client.post("/auth/login", json={"username": "admin", "password": ADMIN_PASSWORD})
    assert limited.status_code == 429
    assert limited.json()["error"]["details"]["retry_after_seconds"] > 0


async def test_refresh_rotation_and_reuse_detection(client: httpx.AsyncClient, technician: Actor) -> None:
    first = await client.post("/auth/refresh", json={"refresh_token": technician.refresh_token})
    assert first.status_code == 200
    new_refresh = first.json()["refresh_token"]
    assert new_refresh != technician.refresh_token
    reuse = await client.post("/auth/refresh", json={"refresh_token": technician.refresh_token})
    assert reuse.status_code == 401
    # Reuse revokes the whole token family, including the newest token and access tokens.
    assert (await client.post("/auth/refresh", json={"refresh_token": new_refresh})).status_code == 401
    assert (await client.get("/auth/me", headers=technician.headers)).status_code == 401


async def test_logout_and_password_change(client: httpx.AsyncClient, technician: Actor) -> None:
    resp = await client.post("/auth/logout", headers=technician.headers,
                             json={"refresh_token": technician.refresh_token})
    assert resp.status_code == 204
    assert (await client.post("/auth/refresh", json={"refresh_token": technician.refresh_token})).status_code == 401
    weak = await client.post("/auth/change-password", headers=technician.headers,
                             json={"current_password": TECH_PASSWORD, "new_password": "short"})
    assert weak.status_code == 422
    ok = await client.post("/auth/change-password", headers=technician.headers,
                           json={"current_password": TECH_PASSWORD, "new_password": "A-new-Passphrase-77"})
    assert ok.status_code == 204
    assert (await client.get("/auth/me", headers=technician.headers)).status_code == 401
    relogin = await client.post("/auth/login", json={"username": "tech", "password": "A-new-Passphrase-77"})
    assert relogin.status_code == 200


async def test_technician_cannot_use_admin_endpoints(client: httpx.AsyncClient, technician: Actor) -> None:
    for method, path in (("GET", "/admin/users"), ("GET", "/admin/model-configurations"),
                         ("GET", "/admin/audit-events"), ("GET", "/admin/policy"),
                         ("POST", "/instruments/sim-dmm-01/disconnect")):
        resp = await client.request(method, path, headers=technician.headers)
        assert resp.status_code == 403, path


async def test_user_management_and_last_admin_protection(client: httpx.AsyncClient, admin: Actor) -> None:
    created = await client.post("/admin/users", headers=admin.headers, json={
        "username": "Bench.Tech", "display_name": "Bench Tech", "password": "Bench-Password-2026",
        "role": "technician"})
    assert created.status_code == 201 and created.json()["username"] == "bench.tech"
    dup = await client.post("/admin/users", headers=admin.headers, json={
        "username": "bench.tech", "display_name": "x", "password": "Bench-Password-2026",
        "role": "technician"})
    assert dup.status_code == 409
    demote_self = await client.patch(f"/admin/users/{admin.user_id}", headers=admin.headers,
                                     json={"role": "technician"})
    assert demote_self.status_code == 409
    audit = (await client.get("/admin/audit-events", headers=admin.headers)).json()
    actions = {e["action"] for e in audit}
    assert {"auth.login", "admin.user_created"} <= actions


async def test_model_configuration_lifecycle_and_secret_protection(
    client: httpx.AsyncClient, admin: Actor, services: AppServices
) -> None:
    key = "fake-gemini-key-for-tests-123456"
    no_key = await client.post("/admin/model-configurations", headers=admin.headers, json={
        "provider": "gemini", "display_name": "Gemini", "model_identifier": "gemini-test-model"})
    assert no_key.status_code == 422
    created = await client.post("/admin/model-configurations", headers=admin.headers, json={
        "provider": "gemini", "display_name": "Gemini main", "model_identifier": "gemini-test-model",
        "api_key": key, "max_output_tokens": 4096, "timeout_seconds": 45})
    assert created.status_code == 201, created.text
    cfg = created.json()
    assert cfg["has_api_key"] and cfg["api_key_hint"] == "****3456"
    assert key not in created.text
    for path in ("/admin/model-configurations", f"/admin/model-configurations/{cfg['id']}/revisions",
                 "/admin/audit-events", "/ai/models"):
        assert key not in (await client.get(path, headers=admin.headers)).text, path
    async with services.session_factory() as db:
        from app.ai.model_management.models import ModelConfiguration

        row = await db.get(ModelConfiguration, __import__("uuid").UUID(cfg["id"]))
        assert row is not None and row.api_key_ciphertext and key not in row.api_key_ciphertext
        assert services.cipher.decrypt(row.api_key_ciphertext) == key

    unimplemented = await client.post("/admin/model-configurations", headers=admin.headers, json={
        "provider": "anthropic", "display_name": "Claude", "model_identifier": "x", "api_key": "k" * 20})
    assert unimplemented.status_code == 422

    mock = await client.post("/admin/model-configurations", headers=admin.headers, json={
        "provider": "mock", "display_name": "Mock", "model_identifier": "fwc-mock-diagnostician-1"})
    assert mock.status_code == 201
    assert (await client.post(f"/admin/model-configurations/{mock.json()['id']}/set-default",
                              headers=admin.headers)).json()["is_default"] is True
    listed = (await client.get("/admin/model-configurations", headers=admin.headers)).json()
    assert [c["is_default"] for c in listed].count(True) == 1

    tested = await client.post(f"/admin/model-configurations/{mock.json()['id']}/test",
                               headers=admin.headers, json={})
    assert tested.json()["ok"] is True
    patched = await client.patch(f"/admin/model-configurations/{cfg['id']}", headers=admin.headers,
                                 json={"display_name": "Gemini renamed", "clear_api_key": True,
                                       "enabled": False})
    assert patched.status_code == 200 and patched.json()["has_api_key"] is False
    revisions = (await client.get(f"/admin/model-configurations/{cfg['id']}/revisions",
                                  headers=admin.headers)).json()
    assert [r["change_type"] for r in revisions] == ["updated", "created"]
    assert (await client.delete(f"/admin/model-configurations/{cfg['id']}", headers=admin.headers)).status_code == 204
    usage = (await client.get("/admin/usage-summary", headers=admin.headers)).json()
    assert any(u["provider"] == "mock" for u in usage)


async def test_policy_and_catalog(client: httpx.AsyncClient, admin: Actor, technician: Actor) -> None:
    policy = (await client.get("/admin/policy", headers=admin.headers)).json()
    assert policy["allow_provider_fallback"] is False
    policy["max_model_turns_per_session"] = 25
    assert (await client.put("/admin/policy", headers=admin.headers, json=policy)).status_code == 200
    bad = {**policy, "allow_provider_fallback": True}
    assert (await client.put("/admin/policy", headers=admin.headers, json=bad)).status_code == 422
    providers = (await client.get("/ai/providers", headers=technician.headers)).json()
    status = {p["kind"]: p["implemented"] for p in providers}
    assert status["gemini"] and status["mock"] and not status["anthropic"] and not status["openai"]
    scenarios = (await client.get("/simulator/scenarios", headers=technician.headers)).json()
    assert len(scenarios) == 8 and all("faults" not in s for s in scenarios)
    instruments = (await client.get("/instruments", headers=technician.headers)).json()
    zoyi = next(i for i in instruments if i["instrument_id"] == "zoyi-zt703s")
    assert zoyi["driver_status"] == "not_implemented" and zoyi["functions"] == []
    components = (await client.get("/components?q=uln", headers=technician.headers)).json()
    assert components[0]["part_number"] == "ULN2003A"
    tools = (await client.get("/tools", headers=technician.headers)).json()
    assert any(t["availability"] == "unavailable" for t in tools["tools"])
    status_resp = (await client.get("/system/status", headers=technician.headers)).json()
    assert status_resp["credential_encryption"] == "configured"
    assert (await client.get("/health")).json()["status"] == "ok"
    assert (await client.get("/health/ready")).json()["database"] == "ok"
