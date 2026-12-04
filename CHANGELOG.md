# Changelog

All notable changes are documented here. The format follows Keep a Changelog; versions follow semantic versioning (0.x = initial development).

## [0.1.0] - Unreleased

### Added
- Instrument abstraction layer (`fwc_instruments`) with typed probe points, readings labelled by source type, capabilities and transports.
- Simulator (`fwc_simulator`): FWC-RB4 relay-driver board, nodal resistance solver, behavioural energised model, 8 hidden-fault scenarios, simulated multimeter.
- Backend: FastAPI app, PostgreSQL persistence with Alembic, Argon2id passwords, JWT access tokens with rotating refresh tokens and reuse detection, login rate limiting, RBAC, audit log, secret-redacting logs.
- AI: provider abstraction, Google Gemini provider (google-genai), deterministic mock provider, encrypted model configurations with history, testing, discovery and usage logs.
- Diagnostics: session state machine, tool registry (19 implemented tools, 25 registered as unavailable), code-enforced safety rules, orchestrator with budgets/retries/fallback/cancellation/recovery, technician requests, manual entry, structured reports (JSON/Markdown), WebSocket events.
- Desktop: Tauri 2 + React workstation with design system, dark/light themes, i18n (English, partial Arabic), all primary sections, OS credential-store sign-in persistence, native report export.
- Deployment artefacts: Dockerfile, Docker Compose stack, reverse-proxy templates, backup script; CI workflow.
- AI providers: Anthropic Claude (official SDK), OpenAI and any OpenAI-compatible endpoint (DeepSeek, Groq, Mistral, OpenRouter, xAI, Together, local Ollama) with HTTPS/public-address checks; administrator CLI for server-side keys (`set-provider-key`, `list-models`, `use-model`, `test-model`).
- Native production deployment (systemd + nginx + PostgreSQL) with daily database backups, `scripts/verify_deployment.py` and `scripts/evaluate_scenarios.py`.
- Desktop: separate local and production modes (`tauri:dev`, `tauri:dev:prod`).

### Fixed
- Provider retries now wait for the rate-limit window the provider names; daily quotas are not retried.
- Malformed tool calls (Gemini `MALFORMED_FUNCTION_CALL`, invalid JSON arguments) are returned to the model instead of failing the session.
