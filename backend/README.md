# Backend

FastAPI modular monolith: API, authentication and authorization, AI provider layer, diagnostic orchestration, simulator integration, persistence and reports.

## Layout

| Path | Purpose |
|---|---|
| `app/main.py`, `app/asgi.py` | App factory (services container, lifespan, routers) and ASGI entry point |
| `app/cli.py` | `fwc-admin`: `create-admin`, `generate-secrets`, `check-config` |
| `app/configuration/` | Environment-based settings (`FWC_*`) |
| `app/core/` | Errors, logging with redaction, security primitives, credential encryption, rate limiter |
| `app/database/` | Declarative base, portable types, engine and session factory, model registry |
| `app/api/` | Service container, system/health and catalog routers |
| `app/authentication/`, `app/authorization/`, `app/audit/`, `app/administration/` | Identity, permissions, audit trail, users and policy |
| `app/ai/` | Providers, model management, tools, orchestration, prompts |
| `app/sessions/`, `app/diagnostics/`, `app/measurements/` | Session aggregate and lifecycle, technician requests and findings, measurements |
| `app/instruments/`, `app/components/`, `app/reports/`, `app/events/` | Instrument registry, component library, reports, live events |
| `migrations/` | Alembic environment and revisions |
| `tests/` | Unit, integration (API-level end to end) and opt-in live tests |

## Run

See [docs/DEVELOPMENT.md](../docs/DEVELOPMENT.md). Short version (from this directory): `.venv\Scripts\alembic upgrade head`, then `.venv\Scripts\uvicorn app.asgi:app --port 8000`.

## Test

`.venv\Scripts\python -m pytest -q` (SQLite) or with `FWC_TEST_DATABASE_URL` set (PostgreSQL).

## Status and limitations

All first-milestone features are implemented and tested with the mock provider and the simulator. Gemini is implemented but not verified with a live key. Single API process (in-process runner, rate limiter and event bus).
