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
