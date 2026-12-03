# Architecture

## System view

```
 Technician's Windows PC                                  Server (shared host)
 +-----------------------------------+                   +--------------------------------------+
 | FixWithClicks desktop (Tauri 2)   |  HTTPS + WSS      | reverse proxy (TLS)                  |
 |  React UI  ---------------------------------------->  |   -> fixwithclicks-api (FastAPI)     |
 |  Rust shell: OS credential store, |   /api/v1          |        |-- auth, RBAC, audit         |
 |              native save dialog   |                    |        |-- sessions + state machine  |
 +-----------------------------------+                    |        |-- orchestrator -> tool reg. |
 | (future) hardware bridge          |                    |        |-- AI providers (Gemini/mock)|
 |   USB/serial instruments, ESP32   |                    |        |-- simulator (in-process)    |
 +-----------------------------------+                    |   -> fixwithclicks-db (PostgreSQL)   |
                                                          +--------------------------------------+
                                                                       |
                                                          Google Gemini API (customer's key)
```

The backend never assumes it can reach USB devices on the technician's computer. Local instruments will be reached through a desktop-side hardware bridge that forwards validated readings to the backend (see [HARDWARE_ARCHITECTURE.md](HARDWARE_ARCHITECTURE.md)). Today the instruments are the in-process simulator and manual entry.

## Components

| Component | Location | Responsibility |
|---|---|---|
| Desktop UI | `apps/desktop/src` | Workstation UI, API client, live events, i18n, design system |
| Desktop shell | `apps/desktop/src-tauri` | Native window, credential store, file export |
| API layer | `backend/app/api`, `*/router.py` | HTTP/WS endpoints, request validation, error shape |
| Authentication | `backend/app/authentication` | Login, refresh rotation, logout, password change |
| Authorization | `backend/app/authorization` | Roles and permissions, enforced per endpoint |
| Audit | `backend/app/audit` | Append-only security/administration trail |
| Administration | `backend/app/administration` | Users, diagnostic policy (budgets, fallback) |
| Model management | `backend/app/ai/model_management` | Encrypted provider configs, revisions, tests, usage |
| AI providers | `backend/app/ai/providers` | Provider-neutral interface, Gemini, mock, registry |
| Tool registry | `backend/app/ai/tools` | Typed tool definitions, safety rules, handlers, executor |
| Orchestrator | `backend/app/ai/orchestration` | Bounded model/tool loop, runner, context building |
| Prompts | `backend/app/ai/prompts` | Versioned system prompts |
| Sessions | `backend/app/sessions` | Session aggregate, state machine, lifecycle, timeline |
| Diagnostics | `backend/app/diagnostics` | Technician requests, hypotheses, observations, diagnoses, repairs |
| Measurements | `backend/app/measurements` | Measurement records, unit normalisation |
| Instruments | `backend/app/instruments` | Instrument registry/runtime (simulated, manual) |
| Components | `backend/app/components` | Sourced component library |
| Reports | `backend/app/reports` | Report snapshot generation, Markdown rendering |
| Events | `backend/app/events` | In-process pub/sub and WebSocket stream |
| Instrument contracts | `integrations/instruments` | `Instrument`, `Transport`, value types |
| Simulator | `simulator` | Boards, scenarios, simulated multimeter |

## Dependency rules

- `fwc_instruments` depends on nothing. `fwc_simulator` depends only on `fwc_instruments`. The backend depends on both.
- AI providers never call tools or instruments. They return tool calls; the orchestrator validates and executes them through the executor. This is the single authorised path to effects.
- Routers call services; services own transactions; handlers never change session status (the orchestrator applies outcomes).
- The desktop UI depends only on the HTTP/WS API and two Tauri commands.

## Request flow of one diagnostic step

1. The orchestrator builds the model context (system prompt version, session context, history) and calls the configured provider.
2. The provider returns text and/or tool calls; they are stored as an assistant message and `ToolInvocation` rows.
3. For each invocation, the executor validates arguments (Pydantic, `extra="forbid"`), the handler applies safety rules, and either completes it, rejects it (the model is told why), or creates a `TechnicianRequest` and the session waits.
4. The technician answers in the desktop app (exactly once per request). The handler's resume phase acquires the reading (simulator) or records the typed value (manual entry).
5. When every call of the turn is resolved, results go back to the model as one tool-result message. Budgets bound the loop.

## Scaling limitations (accepted for the first release)

- One API process: the session runner, login rate limiter and WebSocket event bus are in-process. Horizontal scaling needs a shared lock/queue and a shared pub/sub. Optimistic versioning on sessions already prevents conflicting writes.
- The simulator runs inside the API process (cheap, deterministic).

## Technology choices

See [decisions/](decisions/) for the reasoning behind Tauri, FastAPI, PostgreSQL, the provider abstraction, the state machine, the simulator approach and the credential handling.
