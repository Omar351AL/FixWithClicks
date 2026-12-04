"""Provider-neutral AI interface.

The orchestrator talks only to :class:`AIProvider`. Each provider converts these neutral
types to and from its own SDK. Providers never execute tools: they return tool *calls*
that the orchestrator validates and executes through the tool registry.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class ProviderCapability(StrEnum):
    TEXT_GENERATION = "text_generation"
    STRUCTURED_OUTPUT = "structured_output"
    TOOL_CALLING = "tool_calling"
    STREAMING = "streaming"
    IMAGE_INPUT = "image_input"
    DOCUMENT_INPUT = "document_input"
    MODEL_DISCOVERY = "model_discovery"
    USAGE_REPORTING = "usage_reporting"


@dataclass(slots=True)
class ToolCall:
    call_id: str
    name: str
    arguments: dict[str, Any]
    #: Opaque provider data that must be echoed back (e.g. Gemini thought signatures).
    provider_data: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ToolResult:
    call_id: str
    name: str
    content: dict[str, Any]
    is_error: bool = False


@dataclass(slots=True)
class Message:
    role: MessageRole
    text: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_results: list[ToolResult] = field(default_factory=list)
    provider_data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "role": self.role.value,
            "text": self.text,
            "tool_calls": [
                {"call_id": c.call_id, "name": c.name, "arguments": c.arguments,
                 "provider_data": c.provider_data}
                for c in self.tool_calls
            ],
            "tool_results": [
                {"call_id": r.call_id, "name": r.name, "content": r.content,
                 "is_error": r.is_error}
                for r in self.tool_results
            ],
            "provider_data": self.provider_data,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Message:
        return cls(
            role=MessageRole(data["role"]),
            text=data.get("text"),
            tool_calls=[
                ToolCall(c["call_id"], c["name"], c.get("arguments") or {},
                         c.get("provider_data") or {})
                for c in data.get("tool_calls") or []
            ],
            tool_results=[
                ToolResult(r["call_id"], r["name"], r.get("content") or {},
                           bool(r.get("is_error")))
                for r in data.get("tool_results") or []
            ],
            provider_data=data.get("provider_data") or {},
        )


@dataclass(frozen=True, slots=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(slots=True)
class GenerationRequest:
    model: str
    system_prompt: str
    messages: list[Message]
    tools: list[ToolSpec]
    max_output_tokens: int = 2048
    temperature: float | None = None
    top_p: float | None = None
    timeout_seconds: float = 60.0


@dataclass(frozen=True, slots=True)
class Usage:
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None


@dataclass(slots=True)
class GenerationResponse:
    text: str | None
    tool_calls: list[ToolCall]
    usage: Usage
    finish_reason: str | None = None
    model_version: str | None = None
    provider_data: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ModelInfo:
    identifier: str
    display_name: str | None = None
    description: str | None = None
    input_token_limit: int | None = None
    output_token_limit: int | None = None
    supports_generation: bool = True


@dataclass(frozen=True, slots=True)
class ConnectionTestResult:
    ok: bool
    message: str
    model_found: bool | None = None
    usage: Usage | None = None


class ProviderErrorKind(StrEnum):
    AUTHENTICATION = "authentication"
    PERMISSION = "permission"
    QUOTA_OR_RATE_LIMIT = "quota_or_rate_limit"
    TIMEOUT = "timeout"
    INVALID_REQUEST = "invalid_request"
    MODEL_NOT_FOUND = "model_not_found"
    UNAVAILABLE = "unavailable"
    CONTENT_BLOCKED = "content_blocked"
    CONFIGURATION = "configuration"
    CANCELLED = "cancelled"
    UNKNOWN = "unknown"


_RETRYABLE = {
    ProviderErrorKind.QUOTA_OR_RATE_LIMIT,
    ProviderErrorKind.TIMEOUT,
    ProviderErrorKind.UNAVAILABLE,
}


class ProviderError(Exception):
    """Normalised provider failure. ``message`` must be safe to display."""

    def __init__(
        self,
        kind: ProviderErrorKind,
        message: str,
        *,
        status_code: int | None = None,
        retry_after_seconds: float | None = None,
        retryable: bool | None = None,
    ):
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.status_code = status_code
        # Wait suggested by the provider (Retry-After header, Gemini RetryInfo), if any.
        self.retry_after_seconds = retry_after_seconds
        # Explicit override, e.g. a daily quota that no short wait can clear.
        self._retryable = retryable

    @property
    def retryable(self) -> bool:
        return self.kind in _RETRYABLE if self._retryable is None else self._retryable


_DURATION = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*s?\s*$")
_RETRY_IN_TEXT = re.compile(r"retry in (\d+(?:\.\d+)?)\s*s", re.IGNORECASE)


def parse_retry_after(value: object) -> float | None:
    """Seconds from a Retry-After header or a protobuf duration such as ``"37s"``."""
    if value is None:
        return None
    match = _DURATION.match(str(value))
    if match is None:
        return None
    seconds = float(match.group(1))
    return seconds if 0 <= seconds <= 3600 else None


def is_daily_quota(text: str) -> bool:
    """True for quota messages about a per-day limit (retrying within minutes cannot help)."""
    lowered = (text or "").lower()
    return "per day" in lowered or "perday" in lowered or "daily" in lowered


def retry_after_from_text(text: str) -> float | None:
    """Seconds from messages such as "Please retry in 37.2s."."""
    match = _RETRY_IN_TEXT.search(text or "")
    return parse_retry_after(match.group(1)) if match else None


class AIProvider(ABC):
    """Base class for AI providers."""

    kind: str

    @abstractmethod
    def capabilities(self) -> frozenset[ProviderCapability]: ...

    @abstractmethod
    async def generate(self, request: GenerationRequest) -> GenerationResponse: ...

    @abstractmethod
    async def test_connection(self, model: str, *, generate: bool = False) -> ConnectionTestResult:
        """Verify credentials and model availability.

        With ``generate=False`` the test must not consume generation tokens.
        """

    async def list_models(self) -> list[ModelInfo]:
        raise ProviderError(
            ProviderErrorKind.CONFIGURATION, f"Provider {self.kind} does not support model discovery"
        )

    async def aclose(self) -> None:  # noqa: B027 - optional hook
        """Release network resources."""
