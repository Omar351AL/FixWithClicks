"""Administrators can configure any OpenAI-compatible endpoint, safely."""

from __future__ import annotations

import httpx
import pytest

from tests.conftest import Actor


@pytest.fixture
def public_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    async def public(*_a: object, **_k: object) -> None:
        return None

    monkeypatch.setattr("app.ai.model_management.service.ensure_public_endpoint", public)


async def test_openai_compatible_configuration(client: httpx.AsyncClient, admin: Actor, public_dns: None) -> None:
    missing = await client.post("/admin/model-configurations", headers=admin.headers, json={
        "provider": "openai_compatible", "display_name": "DeepSeek", "model_identifier": "deepseek-chat",
        "api_key": "fake-deepseek-key-1234567"})
    assert missing.status_code == 422
    created = await client.post("/admin/model-configurations", headers=admin.headers, json={
        "provider": "openai_compatible", "display_name": "DeepSeek", "model_identifier": "deepseek-chat",
        "api_key": "fake-deepseek-key-1234567", "base_url": "https://api.deepseek.com/v1/"})
    assert created.status_code == 201, created.text
    cfg = created.json()
    assert cfg["base_url"] == "https://api.deepseek.com/v1"
    assert cfg["temperature"] is None  # sampling only when explicitly chosen
    assert "fake-deepseek-key" not in created.text
    patched = await client.patch(f"/admin/model-configurations/{cfg['id']}", headers=admin.headers,
                                 json={"base_url": "https://openrouter.ai/api/v1", "temperature": 0.3})
    assert patched.json()["base_url"] == "https://openrouter.ai/api/v1" and patched.json()["temperature"] == 0.3
    cleared = await client.patch(f"/admin/model-configurations/{cfg['id']}", headers=admin.headers,
                                 json={"temperature": None})
    assert cleared.json()["temperature"] is None


async def test_private_and_insecure_endpoints_are_refused(client: httpx.AsyncClient, admin: Actor) -> None:
    for url in ("https://127.0.0.1/v1", "https://169.254.169.254/latest", "http://api.example.com/v1",
                "https://user:secret@api.example.com/v1"):
        resp = await client.post("/admin/model-configurations", headers=admin.headers, json={
            "provider": "openai_compatible", "display_name": "Bad", "model_identifier": "m",
            "api_key": "fake-key-123456789", "base_url": url})
        assert resp.status_code == 422, url


async def test_anthropic_configuration_never_sends_sampling(client: httpx.AsyncClient, admin: Actor) -> None:
    created = await client.post("/admin/model-configurations", headers=admin.headers, json={
        "provider": "anthropic", "display_name": "Claude", "model_identifier": "claude-test",
        "api_key": "fake-anthropic-key-123456", "temperature": 0.7, "base_url": "https://ignored.example"})
    assert created.status_code == 201
    assert created.json()["temperature"] is None and created.json()["base_url"] is None
    providers = (await client.get("/ai/providers", headers=admin.headers)).json()
    compat = next(p for p in providers if p["kind"] == "openai_compatible")
    assert compat["implemented"] and compat["requires_base_url"] and compat["base_url_presets"]


async def test_cli_provider_key_flow(services, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]
    """`fwc-admin set-provider-key` stores an encrypted key and creates a disabled configuration."""
    from sqlalchemy import select

    from app import cli
    from app.ai.model_management.models import ModelConfiguration

    monkeypatch.setenv("FWC_TEST_KEY", "fake-gemini-cli-key-987654321")
    monkeypatch.setattr(cli, "get_settings", lambda: services.settings)
    code = await cli._set_provider_key(type("Args", (), {
        "provider": "gemini", "name": "Gemini", "base_url": None, "max_output_tokens": 8192,
        "api_key_env": "FWC_TEST_KEY"})())
    assert code == 0
    async with services.session_factory() as db:
        cfg = await db.scalar(select(ModelConfiguration).where(ModelConfiguration.display_name == "Gemini"))
        assert cfg is not None and cfg.enabled is False and cfg.model_identifier == cli.UNSELECTED_MODEL
        assert cfg.api_key_ciphertext and "fake-gemini-cli-key" not in cfg.api_key_ciphertext
        assert services.cipher.decrypt(cfg.api_key_ciphertext) == "fake-gemini-cli-key-987654321"
        assert cfg.max_output_tokens == 8192 and cfg.max_retries == 4
