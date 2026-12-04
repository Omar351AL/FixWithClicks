"""OpenAI-compatible and Anthropic providers and endpoint validation (no network)."""

from __future__ import annotations

import json

import httpx
import pytest
from anthropic.types import Message as AnthropicMessage

from app.ai.providers.base import (
    GenerationRequest,
    Message,
    MessageRole,
    ProviderError,
    ProviderErrorKind,
    ToolCall,
    ToolResult,
    ToolSpec,
)
from app.ai.providers.claude import ClaudeProvider
from app.ai.providers.endpoint_security import ensure_public_endpoint, normalise_base_url
from app.ai.providers.openai_compatible import OpenAICompatibleProvider
from app.ai.providers.registry import PROVIDERS, create_provider

HISTORY = [
    Message(MessageRole.USER, text="context"),
    Message(MessageRole.ASSISTANT, text="Checking supply.",
            tool_calls=[ToolCall("call_1", "measure_voltage", {"positive_probe": {"designator": "TP2"}})]),
    Message(MessageRole.TOOL, text="Technician note: probe slipped",
            tool_results=[ToolResult("call_1", "measure_voltage", {"display": "12.03 V"}),]),
]


# ---------------------------------------------------------------- endpoint security
def test_base_url_validation() -> None:
    assert normalise_base_url("https://api.example.com/v1/", allow_private=False) == "https://api.example.com/v1"
    for bad in ("ftp://x.com", "http://api.example.com/v1", "https://user:pw@x.com/v1",
                "https://x.com/v1?key=1", "https:///v1"):
        with pytest.raises(ProviderError):
            normalise_base_url(bad, allow_private=False)
    assert normalise_base_url("http://127.0.0.1:11434/v1", allow_private=True).startswith("http://127.0.0.1")


@pytest.mark.parametrize("host", ["127.0.0.1", "10.1.2.3", "192.168.1.10", "169.254.169.254", "[::1]", "0.0.0.0"])
async def test_private_addresses_are_refused(host: str) -> None:
    with pytest.raises(ProviderError) as info:
        await ensure_public_endpoint(f"https://{host}/v1", allow_private=False)
    assert info.value.kind is ProviderErrorKind.CONFIGURATION
    await ensure_public_endpoint(f"https://{host}/v1", allow_private=True)  # allowed in dev


# ---------------------------------------------------------------- OpenAI-compatible
def test_openai_message_conversion() -> None:
    msgs = OpenAICompatibleProvider.to_messages("SYSTEM", HISTORY)
    assert msgs[0] == {"role": "system", "content": "SYSTEM"}
    assert msgs[2]["tool_calls"][0]["function"]["name"] == "measure_voltage"
    assert json.loads(msgs[2]["tool_calls"][0]["function"]["arguments"]) == {"positive_probe": {"designator": "TP2"}}
    assert msgs[3] == {"role": "tool", "tool_call_id": "call_1", "content": json.dumps({"display": "12.03 V"})}
    assert msgs[4] == {"role": "user", "content": "Technician note: probe slipped"}


def test_openai_response_parsing_and_invalid_arguments() -> None:
    parsed = OpenAICompatibleProvider.from_response({
        "model": "m",
        "choices": [{"finish_reason": "tool_calls", "message": {"content": None, "tool_calls": [
            {"id": "c1", "type": "function", "function": {"name": "measure_voltage", "arguments": '{"purpose": "x"}'}},
            {"id": "c2", "type": "function", "function": {"name": "test_diode", "arguments": "{not json"}},
        ]}}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
    })
    assert [c.name for c in parsed.tool_calls] == ["measure_voltage", "test_diode"]
    assert parsed.tool_calls[0].arguments == {"purpose": "x"}
    assert "_invalid_arguments" in parsed.tool_calls[1].arguments  # rejected later by validation
    assert parsed.usage.input_tokens == 100 and parsed.text is None


async def test_openai_generate_request_shape_and_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        if "fail" in str(seen["body"]):
            return httpx.Response(429, headers={"Retry-After": "21"}, json={"error": {"message": "Rate limit reached"}})
        return httpx.Response(200, json={"model": "m", "choices": [
            {"finish_reason": "stop", "message": {"content": "Done"}}]})

    provider = OpenAICompatibleProvider(base_url="https://api.example.com/v1", api_key="sk-test-123456789")
    provider._client = httpx.AsyncClient(base_url=provider.base_url, transport=httpx.MockTransport(handler),
                                         headers={"Authorization": "Bearer sk-test-123456789"})

    async def public(*_a: object, **_k: object) -> None:
        return None

    monkeypatch.setattr("app.ai.providers.openai_compatible.ensure_public_endpoint", public)
    req = GenerationRequest(model="m", system_prompt="S", messages=HISTORY,
                            tools=[ToolSpec("measure_voltage", "d", {"type": "object", "properties": {}})],
                            max_output_tokens=500, temperature=None)
    out = await provider.generate(req)
    assert out.text == "Done"
    body = seen["body"]
    assert isinstance(body, dict)
    assert seen["url"] == "https://api.example.com/v1/chat/completions"
    assert body["max_tokens"] == 500 and body["tool_choice"] == "auto" and "temperature" not in body
    req.model = "fail"
    with pytest.raises(ProviderError) as info:
        await provider.generate(req)
    assert info.value.kind is ProviderErrorKind.QUOTA_OR_RATE_LIMIT and info.value.retryable
    assert info.value.retry_after_seconds == 21
    await provider.aclose()


def test_registry_lists_flexible_providers() -> None:
    kinds = {k for k, d in PROVIDERS.items() if d.implemented}
    assert {"gemini", "anthropic", "openai", "openai_compatible", "mock"} <= kinds
    assert PROVIDERS["openai_compatible"].requires_base_url
    with pytest.raises(ProviderError):
        create_provider("openai_compatible", api_key="k" * 12, timeout_seconds=10, base_url=None)
    with pytest.raises(ProviderError):
        create_provider("openai_compatible", api_key="k" * 12, timeout_seconds=10, base_url="http://10.0.0.1/v1")


# ---------------------------------------------------------------- Anthropic Claude
def _claude_message(content: list[dict[str, object]], stop_reason: str = "tool_use") -> AnthropicMessage:
    return AnthropicMessage.model_validate({
        "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-test",
        "content": content, "stop_reason": stop_reason, "stop_sequence": None,
        "usage": {"input_tokens": 50, "output_tokens": 10},
    })


def test_claude_response_parsing_keeps_full_content_for_replay() -> None:
    msg = _claude_message([
        {"type": "thinking", "thinking": "", "signature": "sig-abc"},
        {"type": "text", "text": "Measuring the rail."},
        {"type": "tool_use", "id": "toolu_1", "name": "measure_voltage", "input": {"purpose": "rail"}},
    ])
    parsed = ClaudeProvider.from_message(msg)
    assert parsed.text == "Measuring the rail."
    assert parsed.tool_calls[0].call_id == "toolu_1" and parsed.tool_calls[0].arguments == {"purpose": "rail"}
    stored = parsed.provider_data["anthropic_content"]
    assert stored[0]["type"] == "thinking" and stored[0]["signature"] == "sig-abc"
    # Replayed unchanged on the next request.
    history = [Message(MessageRole.USER, text="ctx"),
               Message(MessageRole.ASSISTANT, text=parsed.text, tool_calls=parsed.tool_calls,
                       provider_data=parsed.provider_data)]
    assert ClaudeProvider.to_messages(history)[1] == {"role": "assistant", "content": stored}


def test_claude_tool_results_and_notes_in_one_user_message() -> None:
    converted = ClaudeProvider.to_messages(HISTORY)
    results = converted[2]
    assert results["role"] == "user"
    assert results["content"][0] == {"type": "tool_result", "tool_use_id": "call_1",
                                     "content": json.dumps({"display": "12.03 V"}), "is_error": False}
    assert results["content"][1] == {"type": "text", "text": "Technician note: probe slipped"}
    assert converted[1]["content"][1]["type"] == "tool_use"  # rebuilt when no stored content


def test_claude_refusal_and_truncation_are_errors() -> None:
    with pytest.raises(ProviderError) as info:
        ClaudeProvider.from_message(_claude_message([{"type": "text", "text": ""}], "refusal"))
    assert info.value.kind is ProviderErrorKind.CONTENT_BLOCKED
    with pytest.raises(ProviderError) as info:
        ClaudeProvider.from_message(_claude_message([{"type": "text", "text": "partial"}], "max_tokens"))
    assert info.value.kind is ProviderErrorKind.CONFIGURATION
