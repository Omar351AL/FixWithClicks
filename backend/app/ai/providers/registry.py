"""Provider kinds, their implementation status and the provider factory.

Implemented:

* ``gemini`` - Google Gemini via the official google-genai SDK;
* ``anthropic`` - Anthropic Claude via the official anthropic SDK;
* ``openai`` - OpenAI Chat Completions (fixed official endpoint);
* ``openai_compatible`` - any service that speaks the OpenAI Chat Completions protocol
  with function calling, at an administrator-supplied HTTPS base URL (presets offered
  for well-known services; private/local endpoints only when explicitly allowed);
* ``mock`` - deterministic FWC-RB4 test procedure (not an AI model).

Whether a specific model supports tool calling depends on the model; use the
connection and generation tests before making a configuration the default.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.ai.providers.base import AIProvider, ProviderCapability, ProviderError, ProviderErrorKind
from app.ai.providers.claude import ClaudeProvider
from app.ai.providers.gemini import GeminiProvider
from app.ai.providers.mock import MOCK_MODEL_ID, MockDiagnosticProvider
from app.ai.providers.openai_compatible import OPENAI_BASE_URL, OpenAICompatibleProvider

P = ProviderCapability


@dataclass(frozen=True, slots=True)
class EndpointPreset:
    label: str
    base_url: str


@dataclass(frozen=True, slots=True)
class ProviderDescriptor:
    kind: str
    display_name: str
    implemented: bool
    requires_api_key: bool
    capabilities: frozenset[ProviderCapability]
    notes: str
    default_model_hint: str | None = None
    requires_base_url: bool = False
    base_url_presets: tuple[EndpointPreset, ...] = field(default_factory=tuple)
    supports_sampling: bool = True

    def to_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "display_name": self.display_name,
            "implemented": self.implemented,
            "requires_api_key": self.requires_api_key,
            "requires_base_url": self.requires_base_url,
            "base_url_presets": [{"label": p.label, "base_url": p.base_url} for p in self.base_url_presets],
            "supports_sampling": self.supports_sampling,
            "capabilities": sorted(c.value for c in self.capabilities),
            "notes": self.notes,
            "default_model_hint": self.default_model_hint,
        }


_TOOLS = frozenset({P.TEXT_GENERATION, P.TOOL_CALLING, P.MODEL_DISCOVERY, P.USAGE_REPORTING})

PROVIDERS: dict[str, ProviderDescriptor] = {
    d.kind: d
    for d in (
        ProviderDescriptor(
            "gemini", "Google Gemini", True, True,
            frozenset({P.TEXT_GENERATION, P.STRUCTURED_OUTPUT, P.TOOL_CALLING, P.STREAMING,
                       P.IMAGE_INPUT, P.DOCUMENT_INPUT, P.MODEL_DISCOVERY, P.USAGE_REPORTING}),
            "Official google-genai SDK. Use 'Discover models' to list models available to your "
            "API key. Free-tier availability differs per model; check your Google AI Studio quota. "
            "FixWithClicks never enables billing.",
        ),
        ProviderDescriptor(
            "anthropic", "Anthropic Claude", True, True,
            frozenset({P.TEXT_GENERATION, P.STRUCTURED_OUTPUT, P.TOOL_CALLING, P.STREAMING,
                       P.IMAGE_INPUT, P.DOCUMENT_INPUT, P.MODEL_DISCOVERY, P.USAGE_REPORTING}),
            "Official anthropic SDK (Messages API with tool use). Use 'Discover models' to list "
            "the models your key can use. Sampling parameters are not sent. Set Max output "
            "tokens to 16000 or more for models that think before answering.",
            supports_sampling=False,
        ),
        ProviderDescriptor(
            "openai", "OpenAI", True, True, _TOOLS,
            "OpenAI Chat Completions with function calling at the official endpoint. Use "
            "'Discover models'. Leave temperature empty for reasoning models.",
            base_url_presets=(EndpointPreset("OpenAI", OPENAI_BASE_URL),),
        ),
        ProviderDescriptor(
            "openai_compatible", "OpenAI-compatible API (any provider)", True, True, _TOOLS,
            "Any service that implements the OpenAI Chat Completions API with function calling "
            "(tools). Enter its HTTPS base URL (ending before /chat/completions) and API key. The "
            "chosen model must support tool calling; verify with 'Test generation'. Private or "
            "local addresses are refused unless the server allows them.",
            requires_base_url=True,
            base_url_presets=(
                EndpointPreset("DeepSeek", "https://api.deepseek.com/v1"),
                EndpointPreset("Groq", "https://api.groq.com/openai/v1"),
                EndpointPreset("Mistral", "https://api.mistral.ai/v1"),
                EndpointPreset("OpenRouter", "https://openrouter.ai/api/v1"),
                EndpointPreset("xAI", "https://api.x.ai/v1"),
                EndpointPreset("Together", "https://api.together.xyz/v1"),
                EndpointPreset("Ollama (local only)", "http://127.0.0.1:11434/v1"),
            ),
        ),
        ProviderDescriptor(
            "mock", "Deterministic mock (testing)", True, False,
            frozenset({P.TEXT_GENERATION, P.TOOL_CALLING}),
            "Fixed FWC-RB4 troubleshooting procedure for automated and offline tests. Not an AI "
            "model.",
            MOCK_MODEL_ID,
        ),
    )
}


def create_provider(
    kind: str,
    *,
    api_key: str | None,
    timeout_seconds: float,
    base_url: str | None = None,
    allow_private_endpoints: bool = False,
) -> AIProvider:
    descriptor = PROVIDERS.get(kind)
    if descriptor is None or not descriptor.implemented:
        raise ProviderError(ProviderErrorKind.CONFIGURATION, f"Provider '{kind}' is not implemented")
    if kind == "gemini":
        return GeminiProvider(api_key or "", timeout_seconds=timeout_seconds)
    if kind == "anthropic":
        return ClaudeProvider(api_key or "", timeout_seconds=timeout_seconds)
    if kind == "openai":
        return OpenAICompatibleProvider(
            base_url=OPENAI_BASE_URL, api_key=api_key, timeout_seconds=timeout_seconds,
            max_tokens_field="max_completion_tokens", provider_label="OpenAI",
        )
    if kind == "openai_compatible":
        if not base_url:
            raise ProviderError(ProviderErrorKind.CONFIGURATION, "A base URL is required for this provider")
        return OpenAICompatibleProvider(
            base_url=base_url, api_key=api_key, timeout_seconds=timeout_seconds,
            allow_private=allow_private_endpoints,
        )
    return MockDiagnosticProvider()
