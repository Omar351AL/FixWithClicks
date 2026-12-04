"""Gemini provider conversion and error normalisation (no network)."""

import base64

import httpx
from google.genai import errors as genai_errors
from google.genai import types

from app.ai.providers.base import Message, MessageRole, ProviderErrorKind, ToolCall, ToolResult
from app.ai.providers.gemini import GeminiProvider
from app.core.logging import register_secret


def test_response_parsing_keeps_signatures_and_drops_thoughts() -> None:
    sig = b"\x01\x02signature"
    response = types.GenerateContentResponse(
        candidates=[
            types.Candidate(
                content=types.Content(
                    role="model",
                    parts=[
                        types.Part(text="internal reasoning", thought=True),
                        types.Part(text="Checking the supply first."),
                        types.Part(
                            function_call=types.FunctionCall(
                                id="fc-1", name="measure_voltage",
                                args={"positive_probe": {"designator": "TP2"}},
                            ),
                            thought_signature=sig,
                        ),
                    ],
                ),
                finish_reason=types.FinishReason.STOP,
            )
        ],
        usage_metadata=types.GenerateContentResponseUsageMetadata(
            prompt_token_count=100, candidates_token_count=20, thoughts_token_count=5,
            total_token_count=125,
        ),
    )
    parsed = GeminiProvider.from_response(response)
    assert parsed.text == "Checking the supply first."
    assert "internal reasoning" not in (parsed.text or "")
    assert len(parsed.tool_calls) == 1
    call = parsed.tool_calls[0]
    assert call.call_id == "fc-1" and call.name == "measure_voltage"
    assert base64.b64decode(call.provider_data["thought_signature"]) == sig
    assert parsed.usage.input_tokens == 100 and parsed.usage.output_tokens == 25


def test_contents_roundtrip_echoes_signature_and_native_id() -> None:
    sig = base64.b64encode(b"sig").decode()
    messages = [
        Message(MessageRole.USER, text="context"),
        Message(MessageRole.ASSISTANT, tool_calls=[
            ToolCall("fc-1", "measure_voltage", {"a": 1},
                     {"native_id": "fc-1", "thought_signature": sig}),
            ToolCall("local-2", "get_pinout", {"part_number": "ULN2003A"}, {}),
        ]),
        Message(MessageRole.TOOL, text="Technician note: probe slipped", tool_results=[
            ToolResult("fc-1", "measure_voltage", {"display": "12.03 V"}),
            ToolResult("local-2", "get_pinout", {"reason": "bad"}, is_error=True),
        ]),
    ]
    contents = GeminiProvider.to_contents(messages)
    assert [c.role for c in contents] == ["user", "model", "user"]
    model_parts = contents[1].parts or []
    assert model_parts[0].thought_signature == b"sig"
    assert model_parts[0].function_call is not None and model_parts[0].function_call.id == "fc-1"
    assert model_parts[1].function_call is not None and model_parts[1].function_call.id is None
    result_parts = contents[2].parts or []
    assert result_parts[0].function_response is not None
    assert result_parts[0].function_response.id == "fc-1"
    assert result_parts[0].function_response.response == {"output": {"display": "12.03 V"}}
    assert result_parts[1].function_response is not None
    assert result_parts[1].function_response.response == {"error": {"reason": "bad"}}
    assert result_parts[2].text == "Technician note: probe slipped"


def _api_error(code: int, status: str, message: str) -> genai_errors.APIError:
    return genai_errors.ClientError(code, {"error": {"code": code, "status": status, "message": message}})


def test_error_normalisation_and_redaction() -> None:
    provider = GeminiProvider("fake-unit-test-gemini-key-0000")
    register_secret("fake-unit-test-gemini-key-0000")
    cases = {
        (400, "INVALID_ARGUMENT", "API key not valid. Please pass a valid API key."): ProviderErrorKind.AUTHENTICATION,
        (403, "PERMISSION_DENIED", "denied"): ProviderErrorKind.PERMISSION,
        (404, "NOT_FOUND", "models/x is not found"): ProviderErrorKind.MODEL_NOT_FOUND,
        (429, "RESOURCE_EXHAUSTED", "Quota exceeded"): ProviderErrorKind.QUOTA_OR_RATE_LIMIT,
        (400, "INVALID_ARGUMENT", "bad schema"): ProviderErrorKind.INVALID_REQUEST,
    }
    for (code, status, message), kind in cases.items():
        assert provider._normalise(_api_error(code, status, message)).kind is kind
    server = genai_errors.ServerError(503, {"error": {"code": 503, "status": "UNAVAILABLE", "message": "x"}})
    err = provider._normalise(server)
    assert err.kind is ProviderErrorKind.UNAVAILABLE and err.retryable
    assert provider._normalise(httpx.ReadTimeout("t")).kind is ProviderErrorKind.TIMEOUT
    leaked = provider._normalise(_api_error(400, "INVALID_ARGUMENT", "key fake-unit-test-gemini-key-0000 bad"))
    assert "fake-unit-test-gemini-key-0000" not in leaked.message


def test_rate_limit_carries_retry_delay() -> None:
    provider = GeminiProvider("fake-unit-test-gemini-key-0000")
    body = {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "Quota exceeded. Please retry in 41.5s.",
                      "details": [{"@type": "type.googleapis.com/google.rpc.QuotaFailure"},
                                  {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "37s"}]}}
    err = provider._normalise(genai_errors.ClientError(429, body))
    assert err.kind is ProviderErrorKind.QUOTA_OR_RATE_LIMIT and err.retry_after_seconds == 37
    # Without RetryInfo the hint in the message is used; other errors carry none.
    err = provider._normalise(_api_error(429, "RESOURCE_EXHAUSTED", "Please retry in 41.5s."))
    assert err.retry_after_seconds == 41.5
    assert provider._normalise(_api_error(400, "INVALID_ARGUMENT", "retry in 5s")).retry_after_seconds is None


def test_daily_quota_is_not_retried() -> None:
    provider = GeminiProvider("fake-unit-test-gemini-key-0000")
    message = ("You exceeded your current quota. * Quota exceeded for metric: generate_content_free_tier_requests, "
               "limit: 20, model: m, description: Generate content requests per day limit exceeded on Free Tier.")
    err = provider._normalise(_api_error(429, "RESOURCE_EXHAUSTED", message))
    assert err.kind is ProviderErrorKind.QUOTA_OR_RATE_LIMIT and not err.retryable
    assert err.message.startswith("Gemini 429 RESOURCE_EXHAUSTED: Daily free-tier request limit reached")
    per_minute = message.replace("per day", "per minute")
    assert provider._normalise(_api_error(429, "RESOURCE_EXHAUSTED", per_minute)).retryable
