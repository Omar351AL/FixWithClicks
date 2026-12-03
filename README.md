# FixWithClicks

**You probe. AI diagnoses.**

FixWithClicks is an intelligent electronics diagnostics platform. An AI model leads the troubleshooting of a circuit board: it reviews the reported fault and board documentation, forms hypotheses, chooses the next measurement, tells the technician exactly where to place the probes, interprets the readings, and narrows the fault down until it can explain the root cause with evidence. The technician does the physical work; instruments (or the technician) supply the measurements.

It is an instrument-connected, tool-driven workstation, not a chatbot. Every model action goes through typed, validated tools, and a deterministic state machine plus code-enforced safety rules decide what actually happens.

> Status: first functional milestone (v0.1.0). The complete diagnostic workflow runs end to end with the built-in simulator and with manual measurement entry. Real instrument drivers, the hardware bridge and the live Gemini path against your key are not yet verified. See [docs/PROGRESS.md](docs/PROGRESS.md).

## What works today

- **Desktop workstation** (Tauri 2 + React + TypeScript): sign-in, overview, diagnostic workspace with live timeline (WebSocket), technician instructions with probe placement, manual reading entry, measurement history, hypotheses, model-generated diagnosis, reports with Markdown/JSON export, instrument and component library views, administration, dark and light themes.
- **Backend** (FastAPI + PostgreSQL + Alembic): authentication with rotating refresh tokens, role-based access (administrator / technician), audit log, encrypted AI credentials, model configuration management, diagnostic session engine, tool registry with safety rules, orchestrator with budgets and restart recovery, structured reports.
- **AI providers**: Google Gemini through the official `google-genai` SDK (requires your API key; not yet verified live in this repository) and a deterministic mock procedure for offline tests. Claude, OpenAI, OpenAI-compatible endpoints and Ollama are listed as planned, not integrated.
- **Simulator**: the FWC-RB4 four-channel relay-driver board with 8 fault scenarios, a simulated multimeter (voltage, resistance, continuity, diode) and physically consistent readings. Simulated data is always labelled.

## Repository layout

| Path | Contents |
|---|---|
| [apps/desktop](apps/desktop/README.md) | Tauri 2 desktop application (React UI + Rust shell) |
| [apps/hardware-bridge](apps/hardware-bridge/README.md) | Planned local bridge for USB/serial instruments (design only) |
| [backend](backend/README.md) | FastAPI backend, orchestration, persistence, migrations, tests |
| [integrations/instruments](integrations/instruments/README.md) | Instrument and transport abstractions (`fwc_instruments`) |
| [integrations/mcp](integrations/mcp/README.md) | MCP adapter design (not implemented) |
| [simulator](simulator/README.md) | Board and instrument simulator (`fwc_simulator`) |
| [firmware](firmware/README.md), [protocols](protocols/README.md) | ESP32 and hardware protocol plans (no firmware yet) |
| [infrastructure](infrastructure/README.md) | Dockerfile, Docker Compose, reverse-proxy templates |
| [scripts](scripts/README.md) | Developer scripts (local PostgreSQL, seed data) |
| [tests](tests/README.md) | Where every test suite lives, diagnostic evaluation |
| [docs](docs/README.md) | Architecture, design system, security, ADRs, progress |

## Quick start (Windows, development)

Prerequisites: Python 3.12, Node.js 24, Rust (stable, MSVC) and the Visual Studio C++ build tools for the desktop shell. No administrator rights or Docker are needed for local development. Full instructions: [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

```powershell
cd backend
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -e ..\integrations\instruments -e ..\simulator -e ".[dev]" pgserver
.venv\Scripts\python ..\scripts\dev_postgres.py init
```

Create `backend/.env` from [.env.example](.env.example), then:

```powershell
.venv\Scripts\alembic upgrade head
.venv\Scripts\fwc-admin create-admin --username admin
.venv\Scripts\uvicorn app.asgi:app --port 8000
```

In a second terminal:

```powershell
cd apps\desktop
npm ci
npm run tauri:dev
```

## Licence

No licence has been selected yet. The repository is public, but that does not grant reuse rights. Third-party components are listed in [docs/THIRD_PARTY_LICENSES.md](docs/THIRD_PARTY_LICENSES.md).
