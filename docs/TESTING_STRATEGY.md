# Testing strategy

No automated test requires paid API access. Results are recorded in [PROGRESS.md](PROGRESS.md) exactly as run; mocked, simulated and live-provider results are reported separately.

## Suites

| Suite | Location | Runs against | What it covers |
|---|---|---|---|
| Instrument contract | `integrations/instruments/tests` | pure Python | Capability/connection enforcement, probe validation, loopback transport |
| Simulator physics | `simulator/tests` | pure Python | Each scenario's electrical behaviour, isolation, replacement, DMM formatting, safety refusal, hidden-fault leakage |
| Backend unit | `backend/tests/unit` | pure Python | Password hashing/policy, JWT, credential cipher and rotation, log redaction, rate limiter, state machine, tool schemas and validation, Gemini conversion and error normalisation |
| Backend integration / E2E | `backend/tests/integration` | SQLite and PostgreSQL | Auth, refresh rotation and reuse detection, RBAC, user admin, credential protection, model management, policy, catalog, all 8 scenarios end to end with the mock provider, model-context leakage, reports, archive, safety rejections, manual entry, pause/resume/cancel/notes, restart recovery, budgets, provider failure, session isolation |
| Live Gemini smoke | `backend/tests/live` | Real Gemini API | Opt-in: `FWC_LIVE_GEMINI_API_KEY` and `FWC_LIVE_GEMINI_MODEL`; skipped otherwise |
| Desktop | `apps/desktop/src/**/*.test.ts(x)` | Vitest + jsdom | API client (token, single-flight refresh, sign-out, errors), login validation and token handling, instruction panel per request kind and Ctrl+Enter, measurement display, form validation, role-based navigation, keyboard accessibility |
| Rust shell | `apps/desktop/src-tauri` | `cargo test` | File-name sanitising for exports |
| Migrations | CI job | PostgreSQL | `alembic upgrade head`, `alembic check` (no drift), `alembic downgrade base` |

## End-to-end workflow coverage

The integration test `test_full_simulated_session` performs, through the HTTP API: administrator configures a model (mock) and it becomes default -> technician creates a simulated session -> start -> model requests tools -> technician confirms actions/probes -> simulator returns readings -> measurements recorded -> model concludes -> technician accepts -> report generated -> report exported -> session reopened. UI-level end-to-end automation of the Tauri window is not yet in place; the same flow was verified manually in the browser preview (see PROGRESS.md).

## Diagnostic evaluation

`tests/diagnostic-evaluation` describes how to score providers against the scenario catalogue. With the mock provider all 8 scenarios reach the expected outcome (asserted in the integration tests). Evaluating Gemini requires a key and is reported separately.

## Commands

```powershell
cd backend; .venv\Scripts\python -m pytest -q
cd simulator; ..\backend\.venv\Scripts\python -m pytest -q
cd integrations\instruments; ..\..\backend\.venv\Scripts\python -m pytest -q
cd apps\desktop; npm test
cd apps\desktop\src-tauri; cargo test
```
