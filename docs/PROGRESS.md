# FixWithClicks - Progress

_Last updated: 2026-12-03._

## Current stage

First functional milestone (Phases 0-1 complete, Phase 2 mostly complete). A complete simulated diagnostic session runs end to end through the desktop UI and the backend with the deterministic mock provider. Nothing is deployed. Gemini is implemented but not verified against a live key.

## Completed and verified

| Area | Evidence |
|---|---|
| Instrument contracts (`fwc_instruments`) | 4/4 tests pass |
| Simulator: FWC-RB4 board, 8 scenarios, simulated DMM | 14/14 physics tests pass |
| Backend: auth (Argon2id, JWT, rotating refresh tokens with reuse detection, rate limiting), RBAC, audit, users, policy | API tests pass |
| Model management: encrypted keys with masked hints, revisions, test, default, discovery, usage, provider errors | API tests pass, including "key never appears in any response" checks |
| Diagnostic engine: state machine, 19 tools + 25 registered unavailable, code-enforced safety, orchestrator (budgets, retries, fallback, cancellation, restart recovery, optimistic locking), technician requests, manual entry, reports | All 8 scenarios end to end with the mock provider reach the expected outcome |
| Alembic migrations on PostgreSQL 16 | `upgrade head`, `downgrade base`, re-upgrade and `alembic check` (no drift) succeeded locally |
| Desktop UI (Tauri 2 + React) | 19/19 Vitest tests; ESLint and `tsc` clean; production web build succeeds |
| Tauri Rust shell | Compiles; 1/1 Rust test; `cargo clippy -D warnings` clean |
| Manual UI verification (browser preview against the real backend and local PostgreSQL, 2026-11-28) | Technician sign-in -> scenario RB4-S06 session -> live WebSocket timeline -> power connect -> 5 voltage readings -> disconnect power -> resistance -> lift U1 pin 16 -> resistance -> lift C7 -> resistance -> conclusion "C7 shorted, fault confirmed" -> technician accepted -> report v1 with simulated-data notice. Ctrl+Enter shortcut, light theme, administrator view (models, usage, provider calls) and model-form validation checked. Two UI defects found and fixed (panel overlap in scrolling columns; "Dc voltage" label). |

## Tests executed (latest runs)

| Suite | Command | Result |
|---|---|---|
| Backend, SQLite | `pytest -q` (backend) | 46 passed, 1 skipped (live Gemini, no credentials) |
| Backend, PostgreSQL 16.2 | `pytest -q` with `FWC_TEST_DATABASE_URL` | 46 passed, 1 skipped |
| Simulator | `pytest -q` (simulator) | 14 passed |
| Instruments | `pytest -q` (integrations/instruments) | 4 passed |
| Python lint | `ruff check .` | clean |
| Desktop | `npm run lint`, `npm run typecheck`, `npm test`, `npm run build` | clean, clean, 19 passed, build OK |
| Rust | `cargo test --lib`, `cargo clippy -- -D warnings` | 1 passed, clean |
| Live Gemini | `tests/live/test_gemini_live.py` | **Not run** - no API key provided |
| Installer build | `npm run tauri:build` | **Not run** - stopped at the owner's request; awaiting go-ahead |
| CI workflow | `.github/workflows/ci.yml` | **Not run yet** - runs after the first push |

Results labelled "mock" or "simulated" are not evidence of AI diagnostic quality on real hardware.

## Pending

1. Push the commits to GitHub (commit author set to the owner's GitHub no-reply address; confirm before pushing).
2. Build and smoke-test the Windows installers (`npm run tauri:build`; downloads NSIS and WiX tooling during bundling).
3. Verify Gemini with the owner's key: opt-in live test, then a full simulated session and an evaluation run over the 8 scenarios.
4. Deploy the backend to the `ems` server (native option) once the hostname is known and the steps are approved.
5. Complete the Arabic translation and RTL review.
6. UI end-to-end automation; MCP adapter; hardware bridge (Phase 3).

## Known bugs

None open. Fixed during this milestone: refresh-token theft detection triggered on logged-out tokens; an unexpected provider exception left a session stuck in ANALYZING (now marked FAILED with a reason); mock procedure phase lookup; UI panel overlap; function label capitalisation.

## Current limitations

- Single API process: in-process session runner, rate limiter and WebSocket bus.
- Only the simulator and manual entry produce measurements; no real instrument driver exists. ZOYI ZT-703S is research only.
- Gemini provider untested against the live API; Claude, OpenAI, OpenAI-compatible and Ollama not integrated.
- Component library: 4 parts, values marked as unverified transcriptions.
- No waveform viewer (no instrument supports waveforms yet). No MFA. Arabic partial.
- The desktop CSP allows any HTTPS/WSS backend because the server URL is configurable.

## Blockers

| Blocker | Needed from |
|---|---|
| Full hostname for the `fixwithclicks` DNS record | Owner |
| Approval to create user, database, systemd service and nginx site on the shared server | Owner |
| Gemini API key for live verification (entered by the owner in the admin UI or the live-test environment variable, never in code) | Owner |
| Project licence | Owner |

## Important decisions

See [decisions/](decisions/README.md): modular monolith (0001), Tauri 2 + React with TypeScript 6 (0002), FastAPI + PostgreSQL + Alembic (0003), provider-neutral AI with Gemini first (0004), deterministic state machine (0005), netlist-based simulator with hidden faults (0006), credential and token handling (0007), npm scripts without shims because of `&` in the path (0008). Deployment: native systemd option recommended for the `ems` server because it has no Docker and its projects run natively.

## Deployment status

Not deployed. Server inspected read-only on 2026-11-28 (see [DEPLOYMENT.md](DEPLOYMENT.md)). Artefacts ready: native systemd unit and steps, Docker image and Compose stack, nginx/Caddy templates, backup script.

## Recommended next task

Push the repository, then verify Gemini end to end with the owner's API key (administrator adds the configuration in the desktop app, runs "Test", then runs scenarios RB4-S02 and RB4-S06), and record the results here separately from the mock results.
