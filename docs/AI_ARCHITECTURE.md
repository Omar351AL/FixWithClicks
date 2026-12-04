# AI architecture

## Provider abstraction

`backend/app/ai/providers/base.py` defines provider-neutral types: `Message` (user / assistant / tool), `ToolCall`, `ToolResult`, `ToolSpec`, `GenerationRequest`, `GenerationResponse`, `Usage`, `ModelInfo`, `ConnectionTestResult`, and a normalised `ProviderError` with kinds (authentication, permission, quota_or_rate_limit, timeout, invalid_request, model_not_found, unavailable, content_blocked, configuration, cancelled, unknown) and a `retryable` flag.

`AIProvider` methods: `capabilities()`, `generate()`, `test_connection(model, generate=False)`, `list_models()`, `aclose()`. Capabilities: text generation, structured output, tool calling, streaming, image input, document input, model discovery, usage reporting. Callers never assume a capability.

## Providers

| Provider | Status | Notes |
|---|---|---|
| Google Gemini (`gemini`) | Implemented | Official `google-genai` 3.6 SDK. Automatic function calling disabled; tool calls returned to the orchestrator. Thought signatures are stored base64 and echoed back unchanged (required by thinking models); thought text is never requested or stored. A `MAX_TOKENS` stop with no output raises a configuration error. Live verification results: see [PROGRESS.md](PROGRESS.md). |
| Anthropic Claude (`anthropic`) | Implemented | Official `anthropic` 1.17 SDK (`AsyncAnthropic`, SDK retries disabled). Assistant content blocks are stored and replayed unchanged; tool results and technician notes go back in one user turn. No sampling parameters are sent (recent Claude models reject them). `refusal` and `max_tokens` stops map to normalised errors. Unit-tested with recorded shapes; not yet verified against a live key. |
| OpenAI (`openai`) | Implemented | Chat Completions over `httpx` (`max_completion_tokens`, `tool_choice: auto`). Unit-tested; not yet verified against a live key. |
| OpenAI-compatible (`openai_compatible`) | Implemented | Same adapter with an administrator-supplied base URL: DeepSeek, Groq, Mistral, OpenRouter, xAI, Together and others (presets offered in the UI), or a local Ollama when private endpoints are explicitly allowed. Unit-tested; not yet verified against a live endpoint. |
| Deterministic mock (`mock`) | Implemented | Fixed FWC-RB4 procedure (`mock.py`) that reasons only from tool results and the public context. For automated tests and demonstrations; labelled as not an AI model. |

Model identifiers are never hard-coded: "Discover models" lists those available to the key, and the administrator chooses. Every adapter disables SDK-level retries (the orchestrator applies policy) and maps provider errors to the normalised kinds. Malformed tool calls (invalid JSON arguments, Gemini `MALFORMED_FUNCTION_CALL`) are reported back to the model as invalid-argument results or a corrective note instead of failing the session.

Retries: transient errors back off 1, 2, 4, 8 s. Rate limits wait for the provider's own hint (Gemini `RetryInfo` or "retry in N s", `Retry-After` for Claude and OpenAI-style endpoints), or 15/30/60 s without one, capped at 90 s, because free tiers allow only a few requests per minute. Daily quotas (Gemini "requests per day", reset at midnight Pacific time) are not retried: the session fails with a clear reason and can be resumed later, or a configured fallback model with its own quota takes over.

### Endpoint security (custom base URLs)

`endpoint_security.py` accepts a base URL only if it is `https` (no credentials, query or fragment) and every address it resolves to is public; loopback, private, link-local, multicast and reserved ranges are refused, and redirects are not followed. Local endpoints such as Ollama require `FWC_ALLOW_PRIVATE_PROVIDER_ENDPOINTS=true` (off by default and intended for single-user local installs only).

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
