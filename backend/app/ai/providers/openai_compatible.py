"""OpenAI-compatible Chat Completions provider.

One implementation for every service that speaks the OpenAI Chat Completions protocol
with function calling: OpenAI itself and compatible endpoints such as DeepSeek, Groq,
Mistral, OpenRouter, xAI, Together, or a local Ollama/vLLM server (local endpoints only
when private endpoints are allowed). The base URL is administrator configuration and is
checked by :mod:`endpoint_security` before every request.

Tool calls are returned to the orchestrator; nothing is executed here.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

import httpx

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
    parse_retry_after,
)
from app.ai.providers.endpoint_security import ensure_public_endpoint, normalise_base_url
from app.core.logging import redact_text, register_secret

OPENAI_BASE_URL = "https://api.openai.com/v1"

_CAPABILITIES = frozenset(
    {
        ProviderCapability.TEXT_GENERATION,
        ProviderCapability.TOOL_CALLING,
        ProviderCapability.MODEL_DISCOVERY,
        ProviderCapability.USAGE_REPORTING,
    }
)


class OpenAICompatibleProvider(AIProvider):
    kind = "openai_compatible"

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str | None,
        timeout_seconds: float = 60.0,
        allow_private: bool = False,
        max_tokens_field: str = "max_tokens",
        provider_label: str = "OpenAI-compatible endpoint",
    ) -> None:
        self.base_url = normalise_base_url(base_url, allow_private=allow_private)
        self._allow_private = allow_private
        self._max_tokens_field = max_tokens_field
        self._label = provider_label
        self._api_key = api_key or ""
        if api_key:
            register_secret(api_key)
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            headers=headers,
            timeout=httpx.Timeout(timeout_seconds, connect=10.0),
            follow_redirects=False,
        )

    def capabilities(self) -> frozenset[ProviderCapability]:
        return _CAPABILITIES

    # ------------------------------------------------------------------ conversion
    @staticmethod
    def to_messages(system_prompt: str, messages: list[Message]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        for msg in messages:
            if msg.role is MessageRole.USER:
                out.append({"role": "user", "content": msg.text or ""})
            elif msg.role is MessageRole.ASSISTANT:
                entry: dict[str, Any] = {"role": "assistant", "content": msg.text or None}
                if msg.tool_calls:
                    entry["tool_calls"] = [
                        {
                            "id": call.call_id,
                            "type": "function",
                            "function": {"name": call.name, "arguments": json.dumps(call.arguments)},
                        }
                        for call in msg.tool_calls
                    ]
                out.append(entry)
            else:
                for result in msg.tool_results:
                    payload = {"error": result.content} if result.is_error else result.content
                    out.append(
                        {
                            "role": "tool",
                            "tool_call_id": result.call_id,
                            "content": json.dumps(payload),
                        }
                    )
                if msg.text:  # technician notes delivered with the results
                    out.append({"role": "user", "content": msg.text})
        return out

    @staticmethod
    def from_response(data: dict[str, Any]) -> GenerationResponse:
        choices = data.get("choices") or []
        if not choices:
            raise ProviderError(ProviderErrorKind.UNKNOWN, "Provider returned no choices")
        choice = choices[0]
        message = choice.get("message") or {}
        calls: list[ToolCall] = []
        for raw in message.get("tool_calls") or []:
            fn = raw.get("function") or {}
            arguments_text = fn.get("arguments") or "{}"
            try:
                arguments = json.loads(arguments_text)
                if not isinstance(arguments, dict):
                    raise ValueError("arguments must be an object")
            except (ValueError, TypeError):
                # Passed on so validation rejects it and the model is told why.
                arguments = {"_invalid_arguments": str(arguments_text)[:2000]}
            calls.append(
                ToolCall(
                    call_id=raw.get("id") or f"call_{uuid.uuid4().hex[:12]}",
                    name=fn.get("name") or "",
                    arguments=arguments,
                )
            )
        content = message.get("content")
        text = content.strip() if isinstance(content, str) and content.strip() else None
        usage = data.get("usage") or {}
        return GenerationResponse(
            text=text,
            tool_calls=calls,
            usage=Usage(
                input_tokens=usage.get("prompt_tokens"),
                output_tokens=usage.get("completion_tokens"),
                total_tokens=usage.get("total_tokens"),
            ),
            finish_reason=choice.get("finish_reason"),
            model_version=data.get("model"),
        )

    def _error(self, response: httpx.Response) -> ProviderError:
        try:
            body = response.json()
            detail = body.get("error", body) if isinstance(body, dict) else body
            message = detail.get("message") if isinstance(detail, dict) else str(detail)
        except ValueError:
            message = response.text[:300]
        message = redact_text(str(message or response.reason_phrase))[:500]
        code = response.status_code
        if code == 401:
            kind = ProviderErrorKind.AUTHENTICATION
        elif code == 403:
            kind = ProviderErrorKind.PERMISSION
        elif code == 404:
            kind = ProviderErrorKind.MODEL_NOT_FOUND
        elif code == 429:
            kind = ProviderErrorKind.QUOTA_OR_RATE_LIMIT
        elif code in (408, 504):
            kind = ProviderErrorKind.TIMEOUT
        elif code >= 500:
            kind = ProviderErrorKind.UNAVAILABLE
        elif code in (400, 422):
            kind = ProviderErrorKind.INVALID_REQUEST
        elif 300 <= code < 400:
            kind = ProviderErrorKind.CONFIGURATION
            message = "Endpoint answered with a redirect; configure the final URL"
        else:
            kind = ProviderErrorKind.UNKNOWN
        retry_after = (
            parse_retry_after(response.headers.get("retry-after"))
            if kind is ProviderErrorKind.QUOTA_OR_RATE_LIMIT
            else None
        )
        return ProviderError(
            kind, f"{self._label} {code}: {message}", status_code=code, retry_after_seconds=retry_after
        )

    async def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        await ensure_public_endpoint(self.base_url, allow_private=self._allow_private)
        try:
            response = await self._client.request(method, path, **kwargs)
        except httpx.TimeoutException:
            raise ProviderError(ProviderErrorKind.TIMEOUT, f"{self._label} request timed out") from None
        except httpx.HTTPError as exc:
            raise ProviderError(
                ProviderErrorKind.UNAVAILABLE, f"Network error contacting {self._label}: {type(exc).__name__}"
            ) from None
        if response.status_code >= 300:
            raise self._error(response)
        try:
            data: dict[str, Any] = response.json()
        except ValueError:
            raise ProviderError(ProviderErrorKind.UNKNOWN, f"{self._label} returned invalid JSON") from None
        return data

    # ------------------------------------------------------------------ operations
    async def generate(self, request: GenerationRequest) -> GenerationResponse:
        body: dict[str, Any] = {
            "model": request.model,
            "messages": self.to_messages(request.system_prompt, request.messages),
            self._max_tokens_field: request.max_output_tokens,
        }
        if request.tools:
            body["tools"] = [
                {
                    "type": "function",
                    "function": {"name": t.name, "description": t.description, "parameters": t.parameters},
                }
                for t in request.tools
            ]
            body["tool_choice"] = "auto"
        if request.temperature is not None:
            body["temperature"] = request.temperature
        if request.top_p is not None:
            body["top_p"] = request.top_p
        data = await self._request("POST", "/chat/completions", json=body, timeout=request.timeout_seconds)
        return self.from_response(data)

    async def list_models(self) -> list[ModelInfo]:
        data = await self._request("GET", "/models")
        models = data.get("data") or data.get("models") or []
        out: list[ModelInfo] = []
        for m in models:
            if isinstance(m, dict) and m.get("id"):
                out.append(ModelInfo(identifier=str(m["id"]), display_name=m.get("name") or m.get("id")))
        return sorted(out, key=lambda m: m.identifier)

    async def test_connection(self, model: str, *, generate: bool = False) -> ConnectionTestResult:
        try:
            models = await self.list_models()
        except ProviderError as err:
            if err.kind in (
                ProviderErrorKind.AUTHENTICATION,
                ProviderErrorKind.PERMISSION,
                ProviderErrorKind.CONFIGURATION,
            ):
                return ConnectionTestResult(ok=False, message=err.message)
            models = []  # some compatible servers do not implement /models
        found = any(m.identifier == model for m in models) if models else None
        if found is False:
            return ConnectionTestResult(
                ok=False,
                message=f"Authenticated, but model '{model}' is not in the endpoint's model list",
                model_found=False,
            )
        if not generate:
            note = (
                "Model listed by the endpoint."
                if found
                else "Endpoint does not list models; run a generation test."
            )
            return ConnectionTestResult(
                ok=bool(found) or not models, message=f"Connected. {note}", model_found=found
            )
        try:
            resp = await self.generate(
                GenerationRequest(
                    model=model,
                    system_prompt="You are a connectivity test. Reply with the single word: OK",
                    messages=[Message(role=MessageRole.USER, text="Connectivity test")],
                    tools=[],
                    max_output_tokens=256,
                    timeout_seconds=30,
                )
            )
        except ProviderError as err:
            return ConnectionTestResult(ok=False, message=err.message, model_found=found)
        return ConnectionTestResult(
            ok=True, message="Generation test succeeded.", model_found=found, usage=resp.usage
        )

    async def aclose(self) -> None:
        await self._client.aclose()
