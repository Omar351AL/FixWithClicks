# AI architecture

## Provider abstraction

`backend/app/ai/providers/base.py` defines provider-neutral types: `Message` (user / assistant / tool), `ToolCall`, `ToolResult`, `ToolSpec`, `GenerationRequest`, `GenerationResponse`, `Usage`, `ModelInfo`, `ConnectionTestResult`, and a normalised `ProviderError` with kinds (authentication, permission, quota_or_rate_limit, timeout, invalid_request, model_not_found, unavailable, content_blocked, configuration, cancelled, unknown) and a `retryable` flag.

`AIProvider` methods: `capabilities()`, `generate()`, `test_connection(model, generate=False)`, `list_models()`, `aclose()`. Capabilities: text generation, structured output, tool calling, streaming, image input, document input, model discovery, usage reporting. Callers never assume a capability.

## Providers

| Provider | Status | Notes |
|---|---|---|
| Google Gemini | Implemented | Official `google-genai` 3.6 SDK. Automatic function calling disabled; tool calls returned to the orchestrator. Thought signatures are stored base64 and echoed back unchanged (required by thinking models); thought text is never requested or stored. SDK retries disabled (the orchestrator applies policy). Model identifiers come only from configuration; "Discover models" lists models available to the key. Connection test without `generate` uses model metadata only (no tokens). **Not yet verified against a live key in this repository.** |
| Deterministic mock | Implemented | Fixed FWC-RB4 procedure (`mock.py`) that reasons only from tool results and the public context. For automated tests and demonstrations; labelled as not an AI model. |
| Anthropic Claude, OpenAI, OpenAI-compatible, Ollama | Planned | Listed with `implemented: false`; cannot be configured. OpenAI-compatible endpoints will require URL allow-listing and egress restrictions before arbitrary URLs are accepted. |

## Model management

Administrators manage `ModelConfiguration` rows: provider, display name, model identifier, enabled, default, capabilities, max output tokens, temperature, top-p, timeout, retries, notes and an encrypted API key. Several configurations per provider are allowed. Every change writes a `ModelConfigurationRevision` snapshot (never containing secrets). Every provider call writes a `ProviderCallLog` (latency, outcome, error kind, token usage) used for the usage and error views. Fallback is a session-policy setting, off by default.

Credentials: Fernet encryption with keys from `FWC_CREDENTIAL_ENCRYPTION_KEYS` (first key encrypts, all decrypt; rotation by prepending a new key). The API returns only `has_api_key` and a masked hint (`****abcd`). Decrypted keys are registered with the log redactor.

## Context given to the model

`backend/app/ai/orchestration/context.py`: session title, device, board identifier, description, reported symptoms, instruction language, bench setup (simulated sessions), board documentation (component pins and nets, equivalent to a schematic), instrument functions and the power state. Simulator scenario ids and fault definitions are excluded (tested in `test_model_context_never_contains_hidden_fault`).

Technician notes typed while tool results are outstanding are delivered together with those results (providers require results to follow calls directly).

## Future multi-agent design (not implemented)

Roles envisaged: lead diagnostic agent, electronics analysis, vision, verification (challenges hypotheses), documentation, report. Design constraints already reflected in the code:

- One orchestrator owns the session state and is the only path to tools and instruments.
- Shared state is structured (hypotheses, observations, measurements, diagnosis), not free conversation.
- Each role would be a bounded call with its own prompt version and model configuration, scheduled by the orchestrator; no agent-to-agent conversations.
- Budgets, cancellation and traceability (provider call logs, events) apply per role.
