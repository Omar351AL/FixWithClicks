# CLAUDE.md - guidance for coding sessions on FixWithClicks

## Read first

1. [docs/PROGRESS.md](docs/PROGRESS.md) - what is done, verified, pending and blocked.
2. [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) - components and boundaries.
3. [docs/DIAGNOSTIC_ENGINE.md](docs/DIAGNOSTIC_ENGINE.md) - state machine, orchestrator, tools, safety.
4. [docs/decisions/](docs/decisions/) - ADRs; do not silently reverse a decision.
5. The README of every directory you change.

## Product in one paragraph

FixWithClicks is a Windows-first desktop workstation in which an AI model leads electronics troubleshooting through typed tools (measurements, technician actions, information, workflow) while a deterministic backend validates every request, enforces safety rules in code, records everything, and produces structured reports. It is not a chatbot and not a website. Tagline: "You probe. AI diagnoses."

## Non-negotiable rules

- Never fake hardware integration, never present simulated data as real, never claim unimplemented features work. Report test results exactly as run.
- Safety rules live in code (`backend/app/ai/tools/safety.py` and handlers), never only in prompts. Resistance/continuity/diode tests require a technician-confirmed de-energised circuit. Active stimulus tools stay unavailable.
- Simulator fault definitions (`FaultSpec`, scenario ids) must never reach model context. Only `Scenario.public_view()` and board documentation may.
- No secrets in code, logs, commits or API responses. Provider keys are Fernet-encrypted; only masked hints leave the backend. Refresh tokens on the desktop go to the OS credential store, never localStorage.
- Authorization is enforced in the backend for every endpoint; hiding UI is not authorization.
- Do not hard-code AI model identifiers; they come from administrator configuration.
- Do not pick a project licence. Do not flash instrument firmware. Do not change shared server infrastructure without approval.

## Layout and boundaries

- `backend/app/` - FastAPI modular monolith. Domain packages: `authentication`, `authorization`, `audit`, `administration`, `ai/{providers,model_management,tools,orchestration,prompts}`, `sessions`, `diagnostics`, `measurements`, `instruments`, `components`, `reports`, `events`, `api`.
- `integrations/instruments/fwc_instruments` - dependency-free instrument/transport contracts. Must not import backend or simulator.
- `simulator/fwc_simulator` - depends only on `fwc_instruments`.
- `apps/desktop/src` - `design-system/` (presentation only), `components/` (shared domain UI), `features/<area>/`, `services/` (API, auth, queries, preferences), `i18n/`.
- `apps/desktop/src-tauri` - minimal Rust shell: credential store + save dialog. Keep it minimal.

## Commands

Windows note: the project path contains `&`, which breaks npm's `.cmd` shims. All npm scripts call tools through `node node_modules/...`; do not reintroduce bare `tsc`/`vite` script commands or use `npx`.

```powershell
# Python (from backend/)
.venv\Scripts\python -m pytest -q                       # SQLite
$env:FWC_TEST_DATABASE_URL = "<from backend/.env>"; .venv\Scripts\python -m pytest -q   # PostgreSQL
.venv\Scripts\ruff check ..                              # lint (root ruff.toml)
.venv\Scripts\alembic revision --autogenerate -m "..."   # then review the migration
.venv\Scripts\alembic upgrade head; .venv\Scripts\alembic check

# Local PostgreSQL (repository root)
backend\.venv\Scripts\python scripts\dev_postgres.py start

# Desktop (from apps/desktop/)
npm run lint; npm run typecheck; npm test; npm run build
npm run tauri:dev       # desktop app against http://127.0.0.1:8000
npm run tauri:build     # NSIS + MSI installers
```

## Conventions

- Python 3.12, strict typing, Pydantic v2 schemas with `extra="forbid"` for model-facing input, SQLAlchemy 2 typed models, timezone-aware UTC datetimes (`app.core.time.utcnow`). Errors raise `app.core.errors.AppError` subclasses.
- Schema changes only through Alembic migrations; run `alembic check` after editing models.
- Session status changes only via `set_status` / the state machine. The `version` column guards concurrent updates; handle `StaleDataError`.
- New tools: add an input model in `ai/tools/arguments.py`, a handler, and a `ToolDefinition` in `registry.py` with safety prerequisites; add tests. Unimplemented tools are registered as UNAVAILABLE with a reason.
- Frontend: TypeScript strict, design-system components only (no ad-hoc colours; use tokens), user-visible strings through i18n (`src/i18n/locales/en.json`), TanStack Query for server state, keyboard-accessible controls.
- Documentation: each meaningful directory has a README (purpose, contents, interactions, how to test, status, limitations). Update `docs/PROGRESS.md` after each milestone with real test results.
- Commits: coherent milestones, conventional prefixes (`feat`, `fix`, `test`, `docs`, `chore`), scanned for secrets before committing.

## Deployment

Target server: the one reached by the `ems` PowerShell alias (confirmed by the owner). It is shared with other production projects and has no Docker; its projects run as systemd services behind nginx with a shared PostgreSQL 16. Use the native deployment in `infrastructure/deployment/native` (own user, venv, database role and database, nginx site). Inspect read-only first; never modify other services, DNS, firewall or shared proxy configuration without approval. The full hostname for the `fixwithclicks` subdomain is still to be confirmed. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Current priorities

See "Recommended next task" in [docs/PROGRESS.md](docs/PROGRESS.md).
