"""Google Gemini provider using the official ``google-genai`` SDK.

* Model identifiers come from administrator configuration; nothing is hard-coded.
* Automatic function calling is disabled: tool calls are returned to the orchestrator,
  which validates and executes them.
* Gemini thinking models attach ``thought_signature`` bytes to parts. They are opaque,
  must be returned unchanged in later turns, and are stored base64-encoded in
  ``provider_data``. Thought *content* is never requested or stored.
* The SDK's own retries are disabled; the orchestrator applies the configured policy.
"""

from __future__ import annotations

import base64
import contextlib
import uuid
from typing import Any

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from app.ai.providers.base import (
    AIProvider,
    ConnectionTestResult,
    GenerationRequest,
    GenerationResponse,
    Message,
    MessageRole,
    ModelInfo,
    ProviderCapability,
    ProviderError,
    ProviderErrorKind,
    ToolCall,
    Usage,
    is_daily_quota,
    parse_retry_after,
    retry_after_from_text,
)
from app.core.logging import redact_text, register_secret

_GEMINI_CAPABILITIES = frozenset(
    {
        ProviderCapability.TEXT_GENERATION,
        ProviderCapability.STRUCTURED_OUTPUT,
        ProviderCapability.TOOL_CALLING,
        ProviderCapability.STREAMING,
        ProviderCapability.IMAGE_INPUT,
        ProviderCapability.DOCUMENT_INPUT,
        ProviderCapability.MODEL_DISCOVERY,
        ProviderCapability.USAGE_REPORTING,
    }
)


def _b64(data: bytes | None) -> str | None:
    return base64.b64encode(data).decode("ascii") if data else None


def _unb64(data: str | None) -> bytes | None:
    return base64.b64decode(data) if data else None


def _strip_model_prefix(name: str) -> str:
    return name.removeprefix("models/")


class GeminiProvider(AIProvider):
    kind = "gemini"

    def __init__(self, api_key: str, *, timeout_seconds: float = 60.0) -> None:
        if not api_key:
            raise ProviderError(ProviderErrorKind.CONFIGURATION, "Gemini API key is not configured")
        register_secret(api_key)
        self._api_key = api_key
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=int(timeout_seconds * 1000),
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )

    def capabilities(self) -> frozenset[ProviderCapability]:
        return _GEMINI_CAPABILITIES

    # ------------------------------------------------------------------ conversion
    @staticmethod
    def to_contents(messages: list[Message]) -> list[types.Content]:
        contents: list[types.Content] = []
        native_ids: dict[str, str] = {}
        for msg in messages:
            if msg.role is MessageRole.USER:
                contents.append(
                    types.Content(role="user", parts=[types.Part(text=msg.text or "")])
                )
            elif msg.role is MessageRole.ASSISTANT:
                parts: list[types.Part] = []
                if msg.text:
                    parts.append(
                        types.Part(
                            text=msg.text,
                            thought_signature=_unb64(msg.provider_data.get("text_signature")),
                        )
                    )
                for call in msg.tool_calls:
                    native_id = call.provider_data.get("native_id")
                    if native_id:
                        native_ids[call.call_id] = native_id
                    parts.append(
                        types.Part(
                            function_call=types.FunctionCall(
                                id=native_id, name=call.name, args=call.arguments
                            ),
                            thought_signature=_unb64(call.provider_data.get("thought_signature")),
                        )
                    )
                if parts:
                    contents.append(types.Content(role="model", parts=parts))
            else:  # TOOL results (plus any technician notes delivered with them)
                parts = [
                    types.Part(
                        function_response=types.FunctionResponse(
                            id=native_ids.get(result.call_id),
                            name=result.name,
                            response=(
                                {"error": result.content} if result.is_error
                                else {"output": result.content}
                            ),
                        )
                    )
                    for result in msg.tool_results
                ]
                if msg.text:
                    parts.append(types.Part(text=msg.text))
                contents.append(types.Content(role="user", parts=parts))
        return contents

    @staticmethod
    def from_response(response: types.GenerateContentResponse) -> GenerationResponse:
        texts: list[str] = []
        text_signature: str | None = None
        calls: list[ToolCall] = []
        finish_reason: str | None = None
        candidates = response.candidates or []
        if candidates:
            cand = candidates[0]
            finish_reason = str(cand.finish_reason.value) if cand.finish_reason else None
            for part in (cand.content.parts if cand.content and cand.content.parts else []):
                if part.thought:  # never keep model thoughts
                    continue
                if part.function_call is not None:
                    fc = part.function_call
                    calls.append(
                        ToolCall(
                            call_id=fc.id or f"call_{uuid.uuid4().hex[:12]}",
                            name=fc.name or "",
                            arguments=dict(fc.args or {}),
                            provider_data={
                                k: v
                                for k, v in {
                                    "native_id": fc.id,
                                    "thought_signature": _b64(part.thought_signature),
                                }.items()
                                if v
                            },
                        )
                    )
                elif part.text:
                    texts.append(part.text)
                    if part.thought_signature and text_signature is None:
                        text_signature = _b64(part.thought_signature)
        if not candidates and response.prompt_feedback and response.prompt_feedback.block_reason:
            raise ProviderError(
                ProviderErrorKind.CONTENT_BLOCKED,
                f"Request blocked by provider: {response.prompt_feedback.block_reason}",
            )
        if finish_reason == "MAX_TOKENS" and not calls and not texts:
            raise ProviderError(
                ProviderErrorKind.CONFIGURATION,
                "Gemini used the whole output-token limit (including thinking) without producing "
                "an answer; increase 'Max output tokens' for this configuration (8192 or more)",
            )
        um = response.usage_metadata
        usage = Usage(
            input_tokens=um.prompt_token_count if um else None,
            output_tokens=(
                (um.candidates_token_count or 0) + (um.thoughts_token_count or 0) if um else None
            ),
            total_tokens=um.total_token_count if um else None,
        )
        return GenerationResponse(
            text="\n".join(texts).strip() or None,
            tool_calls=calls,
            usage=usage,
            finish_reason=finish_reason,
            model_version=response.model_version,
            provider_data={"text_signature": text_signature} if text_signature else {},
        )

    # ------------------------------------------------------------------ errors
    def _normalise(self, exc: BaseException) -> ProviderError:
        if isinstance(exc, ProviderError):
            return exc
        if isinstance(exc, genai_errors.APIError):
            code = exc.code or 0
            status = (exc.status or "").upper()
            raw = redact_text(str(exc.message or status or "Provider error"))[:500]
            lowered = raw.lower()
            if code in (401,) or "api key not valid" in lowered or "api_key_invalid" in lowered:
                kind = ProviderErrorKind.AUTHENTICATION
            elif code == 403:
                kind = ProviderErrorKind.PERMISSION
            elif code == 404:
                kind = ProviderErrorKind.MODEL_NOT_FOUND
            elif code == 429 or status == "RESOURCE_EXHAUSTED":
                kind = ProviderErrorKind.QUOTA_OR_RATE_LIMIT
            elif code in (408, 504) or status == "DEADLINE_EXCEEDED":
                kind = ProviderErrorKind.TIMEOUT
            elif code >= 500:
                kind = ProviderErrorKind.UNAVAILABLE
            elif code == 400:
                kind = ProviderErrorKind.INVALID_REQUEST
            else:
                kind = ProviderErrorKind.UNKNOWN
            retry_after = None
            retryable = None
            if kind is ProviderErrorKind.QUOTA_OR_RATE_LIMIT:
                retry_after = parse_retry_after(_find_retry_delay(exc.details)) or retry_after_from_text(raw)
                if is_daily_quota(raw):
                    retryable = False  # resets at midnight Pacific time; waiting minutes cannot help
                    raw = "Daily free-tier request limit reached for this model. " + raw
            return ProviderError(
                kind,
                f"Gemini {code} {status}: {raw}",
                status_code=code,
                retry_after_seconds=retry_after,
                retryable=retryable,
            )
        if isinstance(exc, (httpx.TimeoutException, TimeoutError)):
            return ProviderError(ProviderErrorKind.TIMEOUT, "Gemini request timed out")
        if isinstance(exc, httpx.HTTPError):
            return ProviderError(
                ProviderErrorKind.UNAVAILABLE,
                f"Network error contacting Gemini: {type(exc).__name__}",
            )
        return ProviderError(
            ProviderErrorKind.UNKNOWN, redact_text(f"{type(exc).__name__}: {exc}")[:500]
        )

    # ------------------------------------------------------------------ operations
    async def generate(self, request: GenerationRequest) -> GenerationResponse:
        declarations = [
            types.FunctionDeclaration(
                name=t.name, description=t.description, parameters_json_schema=t.parameters
            )
            for t in request.tools
        ]
        config = types.GenerateContentConfig(
            system_instruction=request.system_prompt,
            max_output_tokens=request.max_output_tokens,
            temperature=request.temperature,
            top_p=request.top_p,
            tools=[types.Tool(function_declarations=declarations)] if declarations else None,
            tool_config=(
                types.ToolConfig(
                    function_calling_config=types.FunctionCallingConfig(
                        mode=types.FunctionCallingConfigMode.AUTO
                    )
                )
                if declarations
                else None
            ),
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            http_options=types.HttpOptions(timeout=int(request.timeout_seconds * 1000)),
        )
        try:
            response = await self._client.aio.models.generate_content(
                model=request.model,
                contents=self.to_contents(request.messages),  # type: ignore[arg-type]
                config=config,
            )
        except Exception as exc:
            raise self._normalise(exc) from None
        return self.from_response(response)

    async def list_models(self) -> list[ModelInfo]:
        models: list[ModelInfo] = []
        try:
            pager = await self._client.aio.models.list(config={"page_size": 100})
            async for m in pager:
                actions = [a.lower() for a in (m.supported_actions or [])]
                models.append(
                    ModelInfo(
                        identifier=_strip_model_prefix(m.name or ""),
                        display_name=m.display_name,
                        description=m.description,
                        input_token_limit=m.input_token_limit,
                        output_token_limit=m.output_token_limit,
                        supports_generation=(
                            "generatecontent" in actions if actions else True
                        ),
                    )
                )
        except Exception as exc:
            raise self._normalise(exc) from None
        return models

    async def test_connection(self, model: str, *, generate: bool = False) -> ConnectionTestResult:
        try:
            info = await self._client.aio.models.get(model=model)
        except Exception as exc:
            err = self._normalise(exc)
            return ConnectionTestResult(
                ok=False,
                message=err.message,
                model_found=False if err.kind is ProviderErrorKind.MODEL_NOT_FOUND else None,
            )
        message = f"Authenticated. Model '{_strip_model_prefix(info.name or model)}' is available."
        if not generate:
            return ConnectionTestResult(ok=True, message=message, model_found=True)
        try:
            resp = await self.generate(
                GenerationRequest(
                    model=model,
                    system_prompt="You are a connectivity test. Reply with the single word: OK",
                    messages=[Message(role=MessageRole.USER, text="Connectivity test")],
                    tools=[],
                    max_output_tokens=256,
                    temperature=0.0,
                    timeout_seconds=30,
                )
            )
        except ProviderError as err:
            return ConnectionTestResult(ok=False, message=err.message, model_found=True)
        return ConnectionTestResult(
            ok=True,
            message=message + " Generation test succeeded.",
            model_found=True,
            usage=resp.usage,
        )

    async def aclose(self) -> None:
        with contextlib.suppress(Exception):  # best-effort cleanup
            await self._client.aio.aclose()


def _find_retry_delay(obj: Any, depth: int = 0) -> Any:
    """Return the first ``retryDelay`` value in a Gemini error body (google.rpc.RetryInfo)."""
    if depth > 6:
        return None
    if isinstance(obj, dict):
        if "retryDelay" in obj:
            return obj["retryDelay"]
        values: Any = obj.values()
    elif isinstance(obj, list):
        values = obj
    else:
        return None
    for value in values:
        found = _find_retry_delay(value, depth + 1)
        if found is not None:
            return found
    return None


def describe_schema_compatibility(schema: dict[str, Any]) -> list[str]:
    """Return JSON-schema features that Gemini function declarations may reject."""
    issues: list[str] = []
    text = str(schema)
    for feature in ("$ref", "$defs", "allOf", "oneOf"):
        if feature in text:
            issues.append(feature)
    return issues
