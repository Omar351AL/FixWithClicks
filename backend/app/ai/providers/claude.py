"""Anthropic Claude provider using the official ``anthropic`` Python SDK (Messages API).

* Tool calls come back as ``tool_use`` blocks and are returned to the orchestrator;
  results go back as ``tool_result`` blocks in one user message per turn.
* The assistant's complete content (including any thinking blocks) is stored in
  ``provider_data["anthropic_content"]`` and replayed unchanged on later turns, as the
  API requires. Thinking text is not requested; models that return thinking blocks keep
  them opaque.
* Sampling parameters (temperature, top_p) are not sent: current Claude models reject
  them. Depth is left to the model's defaults.
* SDK retries are disabled; the orchestrator applies the configured retry policy.
"""

from __future__ import annotations

import json
from typing import Any

import anthropic
from anthropic import AsyncAnthropic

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
from app.core.logging import redact_text, register_secret

_CAPABILITIES = frozenset(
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


class ClaudeProvider(AIProvider):
    kind = "anthropic"

    def __init__(self, api_key: str, *, timeout_seconds: float = 60.0) -> None:
        if not api_key:
            raise ProviderError(ProviderErrorKind.CONFIGURATION, "Anthropic API key is not configured")
        register_secret(api_key)
        self._client = AsyncAnthropic(api_key=api_key, max_retries=0, timeout=timeout_seconds)

    def capabilities(self) -> frozenset[ProviderCapability]:
        return _CAPABILITIES

    # ------------------------------------------------------------------ conversion
    @staticmethod
    def to_messages(messages: list[Message]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for msg in messages:
            if msg.role is MessageRole.USER:
                out.append({"role": "user", "content": msg.text or ""})
            elif msg.role is MessageRole.ASSISTANT:
                stored = msg.provider_data.get("anthropic_content")
                if stored:
                    out.append({"role": "assistant", "content": stored})
                    continue
                blocks: list[dict[str, Any]] = []
                if msg.text:
                    blocks.append({"type": "text", "text": msg.text})
                blocks += [
                    {"type": "tool_use", "id": c.call_id, "name": c.name, "input": c.arguments}
                    for c in msg.tool_calls
                ]
                if blocks:
                    out.append({"role": "assistant", "content": blocks})
            else:
                content: list[dict[str, Any]] = [
                    {
                        "type": "tool_result",
                        "tool_use_id": r.call_id,
                        "content": json.dumps(r.content),
                        "is_error": r.is_error,
                    }
                    for r in msg.tool_results
                ]
                if msg.text:
                    content.append({"type": "text", "text": msg.text})
                out.append({"role": "user", "content": content})
        return out

    @staticmethod
    def from_message(message: Any) -> GenerationResponse:
        if message.stop_reason == "refusal":
            category = getattr(message.stop_details, "category", None) if message.stop_details else None
            raise ProviderError(
                ProviderErrorKind.CONTENT_BLOCKED,
                f"Claude declined the request (category: {category or 'unspecified'})",
            )
        texts: list[str] = []
        calls: list[ToolCall] = []
        for block in message.content:
            if block.type == "text":
                texts.append(block.text)
            elif block.type == "tool_use":
                calls.append(ToolCall(call_id=block.id, name=block.name, arguments=dict(block.input or {})))
        if message.stop_reason == "max_tokens":
            raise ProviderError(
                ProviderErrorKind.CONFIGURATION,
                "Claude stopped at the output-token limit; increase 'Max output tokens' "
                "for this configuration (16000 or more is recommended)",
            )
        usage = message.usage
        input_tokens = (
            (usage.input_tokens or 0)
            + (getattr(usage, "cache_read_input_tokens", 0) or 0)
            + (getattr(usage, "cache_creation_input_tokens", 0) or 0)
        )
        return GenerationResponse(
            text="\n".join(t for t in texts if t).strip() or None,
            tool_calls=calls,
            usage=Usage(
                input_tokens=input_tokens,
                output_tokens=usage.output_tokens,
                total_tokens=input_tokens + (usage.output_tokens or 0),
            ),
            finish_reason=message.stop_reason,
            model_version=message.model,
            provider_data={"anthropic_content": message.to_dict()["content"]},
        )

    @staticmethod
    def normalise(exc: BaseException) -> ProviderError:
        if isinstance(exc, ProviderError):
            return exc
        message = redact_text(str(getattr(exc, "message", None) or exc))[:500]
        if isinstance(exc, anthropic.AuthenticationError):
            kind = ProviderErrorKind.AUTHENTICATION
        elif isinstance(exc, anthropic.PermissionDeniedError):
            kind = ProviderErrorKind.PERMISSION
        elif isinstance(exc, anthropic.NotFoundError):
            kind = ProviderErrorKind.MODEL_NOT_FOUND
        elif isinstance(exc, anthropic.RateLimitError):
            kind = ProviderErrorKind.QUOTA_OR_RATE_LIMIT
        elif isinstance(exc, anthropic.BadRequestError):
            kind = ProviderErrorKind.INVALID_REQUEST
        elif isinstance(exc, anthropic.APITimeoutError):
            kind = ProviderErrorKind.TIMEOUT
        elif isinstance(exc, anthropic.APIConnectionError):
            kind = ProviderErrorKind.UNAVAILABLE
        elif isinstance(exc, anthropic.APIStatusError):
            kind = ProviderErrorKind.UNAVAILABLE if exc.status_code >= 500 else ProviderErrorKind.UNKNOWN
        else:
            kind = ProviderErrorKind.UNKNOWN
        status = getattr(exc, "status_code", None)
        retry_after = None
        if kind is ProviderErrorKind.QUOTA_OR_RATE_LIMIT:
            response = getattr(exc, "response", None)
            headers = getattr(response, "headers", None)
            retry_after = parse_retry_after(headers.get("retry-after")) if headers is not None else None
        return ProviderError(
            kind,
            f"Claude {status or ''} {message}".strip(),
            status_code=status,
            retry_after_seconds=retry_after,
        )

    # ------------------------------------------------------------------ operations
    async def generate(self, request: GenerationRequest) -> GenerationResponse:
        kwargs: dict[str, Any] = {
            "model": request.model,
            "max_tokens": request.max_output_tokens,
            "system": request.system_prompt,
            "messages": self.to_messages(request.messages),
        }
        if request.tools:
            kwargs["tools"] = [
                {"name": t.name, "description": t.description, "input_schema": t.parameters}
                for t in request.tools
            ]
        try:
            message = await self._client.with_options(timeout=request.timeout_seconds).messages.create(
                **kwargs
            )
        except Exception as exc:
            raise self.normalise(exc) from None
        return self.from_message(message)

    async def list_models(self) -> list[ModelInfo]:
        out: list[ModelInfo] = []
        try:
            async for m in self._client.models.list():
                out.append(
                    ModelInfo(
                        identifier=m.id,
                        display_name=m.display_name,
                        input_token_limit=getattr(m, "max_input_tokens", None),
                        output_token_limit=getattr(m, "max_tokens", None),
                    )
                )
        except Exception as exc:
            raise self.normalise(exc) from None
        return out

    async def test_connection(self, model: str, *, generate: bool = False) -> ConnectionTestResult:
        try:
            info = await self._client.models.retrieve(model)
        except Exception as exc:
            err = self.normalise(exc)
            return ConnectionTestResult(
                ok=False,
                message=err.message,
                model_found=False if err.kind is ProviderErrorKind.MODEL_NOT_FOUND else None,
            )
        message = f"Authenticated. Model '{info.id}' is available."
        if not generate:
            return ConnectionTestResult(ok=True, message=message, model_found=True)
        try:
            resp = await self.generate(
                GenerationRequest(
                    model=model,
                    system_prompt="You are a connectivity test. Reply with the single word: OK",
                    messages=[Message(role=MessageRole.USER, text="Connectivity test")],
                    tools=[],
                    max_output_tokens=2048,
                    timeout_seconds=60,
                )
            )
        except ProviderError as err:
            return ConnectionTestResult(ok=False, message=err.message, model_found=True)
        return ConnectionTestResult(
            ok=True, message=message + " Generation test succeeded.", model_found=True, usage=resp.usage
        )

    async def aclose(self) -> None:
        await self._client.close()
