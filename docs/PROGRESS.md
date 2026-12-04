# FixWithClicks - Progress

_Last updated: 2026-12-04._

## Current stage

Phases 0-1 complete, Phase 2 mostly complete, backend in production. The API runs at `https://fixwithclicks.omaralabed.com/api/v1` (native systemd + nginx + PostgreSQL, isolated from the other services on the shared host). A real AI model (Google Gemini, free tier) has diagnosed the eight simulated scenarios through the production API: 7 of 8 correct. Everything measured so far is simulated; no real instrument is integrated.

## Completed and verified

| Area | Evidence |
|---|---|
| Instrument contracts (`fwc_instruments`) | 4/4 tests pass |
| Simulator: FWC-RB4 board, 8 scenarios, simulated DMM | 14/14 physics tests pass |
| Backend: auth (Argon2id, JWT, rotating refresh tokens with reuse detection, rate limiting), RBAC, audit, users, policy | API tests pass; production checks below |
| Model management: encrypted keys with masked hints, revisions, test, default, discovery, usage, provider errors | API tests pass, including "key never appears in any response" |
| AI providers: Gemini, Claude, OpenAI, OpenAI-compatible endpoints (with SSRF checks), deterministic mock | Unit/API tests pass; **Gemini verified live** (below); Claude/OpenAI/compatible not yet verified with live keys |
| Rate limits: provider retry hints honoured; daily quotas not retried | Unit tests; observed working in production (10 rate-limited calls recovered) |
| Diagnostic engine: state machine, 19 tools + 25 registered unavailable, code-enforced safety, orchestrator, technician requests, manual entry, reports | Mock: 8/8 scenarios end to end; Gemini: see evaluation |
| Alembic migrations on PostgreSQL 16 | Applied in production (`ExecStartPre`), `alembic check` clean locally |
| Desktop UI (Tauri 2 + React) | 19/19 Vitest; ESLint and `tsc` clean; local and production modes kept separate |
| Production deployment (2026-12-03/04) | 20/20 checks of `scripts/verify_deployment.py` over public HTTPS: health, readiness, no website at `/`, API docs disabled, CORS (desktop origins only), administrator and technician sign-in, wrong password rejected, RBAC (technician blocked from admin and model APIs), no API keys in responses, refresh-token rotation and reuse revocation, encryption configured. Certificate valid until 2027-03-03 |
| Production WebSocket and reports (2026-12-04) | `wss://` session events: authenticated, 78 events replayed; invalid token closed with 4401. Report generated (v2) and exported as Markdown with the simulated-data notice |
| Backups | Daily `pg_dump` timer (03:40 UTC, 14 kept, root-only); manual run verified (19 tables in the dump) |
| Isolation of other services | After deployment and all updates, every other systemd service, pm2 process and site matched the pre-deployment baseline. One unrelated site (`lol.fayezalshami.com`) was already returning 502 before deployment and is still 502 on this server; its public DNS now points to another host |
| Desktop against production | Launched with `npm run tauri:dev:prod`; owner signed in as administrator and added the Gemini key through Administration > AI models |

## Gemini evaluation (production, 2026-12-04)

Model `gemini-3.5-flash-lite` (free tier, no billing). Full table and findings: [tests/diagnostic-evaluation](../tests/diagnostic-evaluation/README.md).

| Result | Scenarios |
|---|---|
| Correct | RB4-S02 (U1), RB4-S03 (no board fault), RB4-S04 (K1), RB4-S05 (F1), RB4-S06 (C7), RB4-S07 (U2), RB4-S08 (U3) |
| Incorrect | RB4-S01: blamed K1 contacts after measuring them de-energised (model reasoning error) |

5-15 measurements and 15-33 model turns per session, no repeated measurements, 37-153 s, 195k-464k input tokens per session. First runs of S01 and S03 stopped at the 400k-token session budget; they were re-run with a temporary 1M budget (production policy restored to 400k). A defect in the evaluation harness (answering "yes" to every confirmation) was found and fixed. `gemini-3.6-flash` was the first choice but its free tier allows only 20 requests per day; `gemini-3.8-flash` timed out under load at test time.

## Tests executed (latest runs)

| Suite | Command | Result |
|---|---|---|
| Backend, SQLite | `pytest -q` (backend) | 70 passed, 1 skipped (opt-in live Gemini test) |
| Backend, PostgreSQL 16 | `pytest -q` with `FWC_TEST_DATABASE_URL` | 64 passed, 1 skipped (2026-12-03; not re-run after the retry changes) |
| Simulator / Instruments | `pytest -q` | 14 passed / 4 passed |
| Python lint | `ruff check .` | clean |
| Desktop | `npm run lint`, `npm run typecheck`, `npm test`, `npm run build` | clean, clean, 19 passed, build OK |
| Rust | `cargo test --lib`, `cargo clippy -- -D warnings` | 1 passed, clean |
| CI (GitHub Actions) | `.github/workflows/ci.yml` | green on every push since the pytest import fix (2026-12-03) |
| Live Gemini | production evaluation above | 7/8 correct |
| Installer build | `npm run tauri:build` | **Not run** - waiting for the owner's go-ahead |

Results labelled "mock" or "simulated" are not evidence of diagnostic quality on real hardware.

## Not yet verified

- Manual measurement entry, session pause/resume after a server restart, and the full technician workflow by hand in the desktop app against production (covered by automated tests locally; the owner is testing the app now).
- Claude, OpenAI and OpenAI-compatible providers with live keys.
- Windows installers.

## Pending

1. Owner's hands-on test of the desktop app against production.
2. Decide the default session token budget (400k stops long free-tier sessions; Administration > Session policy).
3. Build and smoke-test the Windows installers when approved.
4. Reduce tokens per turn (context grows each turn) and encourage parallel tool calls.
5. Complete the Arabic translation and RTL review; UI end-to-end automation; MCP adapter; hardware bridge (Phase 3).

## Known bugs

None open in the application. Fixed in this milestone: retries burned free-tier rate limits (now wait for the provider's window); daily quotas were retried (now fail fast with a clear message); evaluation harness answered confirmations it could not observe.

## Current limitations

- Single API process: in-process session runner, rate limiter and WebSocket bus.
- Only the simulator and manual entry produce measurements; no real instrument driver exists. ZOYI ZT-703S is research only.
- Free Gemini tiers are small and change often: `gemini-3.6-flash` allows 20 requests per day; daily quotas reset at midnight Pacific time. A diagnostic session needs 15-35 requests.
- The whole conversation is resent on every model turn, so token use grows with session length.
- While a provider rate limit is being waited out (up to 90 s), the session shows as analysing without a specific message.
- Component library: 4 parts, values marked as unverified transcriptions. No waveform viewer. No MFA. Arabic partial.
- The desktop CSP allows any HTTPS/WSS backend because the server URL is configurable. Production CORS also allows the development origins (`127.0.0.1:1420`, `localhost:1420`) so the development build can be used against it.

## Blockers

| Blocker | Needed from |
|---|---|
| Go-ahead for the Windows installer build | Owner |
| Project licence | Owner |

## Important decisions

See [decisions/](decisions/README.md): modular monolith (0001), Tauri 2 + React with TypeScript 6 (0002), FastAPI + PostgreSQL + Alembic (0003), provider-neutral AI with Gemini first (0004), deterministic state machine (0005), netlist-based simulator with hidden faults (0006), credential and token handling (0007), npm scripts without shims because of `&` in the path (0008). Deployment: native systemd, because the production host has no Docker and its services run natively. AI providers: any provider through Gemini, Claude, OpenAI or an OpenAI-compatible endpoint, configured by an administrator.

## Deployment status

Deployed natively on 2026-12-03 and updated on 2026-12-04 with the multi-provider support and the rate-limit fixes. See [DEPLOYMENT.md](DEPLOYMENT.md) and [infrastructure/deployment/native](../infrastructure/deployment/native/README.md).

## Recommended next task

Owner tests the desktop app against production by hand (sign-in, create a simulated session, follow the AI's instructions, enter a manual measurement, generate a report). Then decide the session token budget and approve the installer build.
