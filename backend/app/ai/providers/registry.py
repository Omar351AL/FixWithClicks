"""Known provider kinds and their implementation status.

Only ``gemini`` (real) and ``mock`` (deterministic test procedure) are implemented.
Other providers are listed as planned so administrators can see the roadmap; they cannot
be enabled and are never presented as integrated.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.ai.providers.base import AIProvider, ProviderCapability, ProviderError, ProviderErrorKind
from app.ai.providers.gemini import GeminiProvider
from app.ai.providers.mock import MOCK_MODEL_ID, MockDiagnosticProvider

P = ProviderCapability


@dataclass(frozen=True, slots=True)
class ProviderDescriptor:
    kind: str
    display_name: str
    implemented: bool
    requires_api_key: bool
    capabilities: frozenset[ProviderCapability]
    notes: str
    default_model_hint: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "display_name": self.display_name,
            "implemented": self.implemented,
            "requires_api_key": self.requires_api_key,
            "capabilities": sorted(c.value for c in self.capabilities),
            "notes": self.notes,
            "default_model_hint": self.default_model_hint,
        }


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
            "mock", "Deterministic mock (testing)", True, False,
            frozenset({P.TEXT_GENERATION, P.TOOL_CALLING}),
            "Fixed FWC-RB4 troubleshooting procedure for automated and offline tests. Not an AI "
            "model.",
            MOCK_MODEL_ID,
        ),
        ProviderDescriptor(
            "anthropic", "Anthropic Claude", False, True, frozenset(),
            "Planned (Phase 7). Not integrated in this release.",
        ),
        ProviderDescriptor(
            "openai", "OpenAI", False, True, frozenset(),
            "Planned (Phase 7). Not integrated in this release.",
        ),
        ProviderDescriptor(
            "openai_compatible", "OpenAI-compatible endpoint", False, True, frozenset(),
            "Planned. Requires endpoint allow-listing and network egress restrictions before "
            "arbitrary URLs can be configured.",
        ),
        ProviderDescriptor(
            "ollama", "Ollama (local inference)", False, False, frozenset(),
            "Planned. Not integrated in this release.",
        ),
    )
}


def create_provider(kind: str, *, api_key: str | None, timeout_seconds: float) -> AIProvider:
    descriptor = PROVIDERS.get(kind)
    if descriptor is None or not descriptor.implemented:
        raise ProviderError(ProviderErrorKind.CONFIGURATION, f"Provider '{kind}' is not implemented")
    if kind == "gemini":
        return GeminiProvider(api_key or "", timeout_seconds=timeout_seconds)
    return MockDiagnosticProvider()
