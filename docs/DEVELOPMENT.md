# Development guide

## Prerequisites (Windows)

| Tool | Version used | Notes |
|---|---|---|
| Python | 3.12 | `py -3.12`; 3.13 also supported by the code, 3.12 is what CI and Docker use |
| Node.js | 24 | npm 11 |
| Rust | stable (1.100) MSVC | `winget install Rustlang.Rustup` (no admin needed) |
| Visual Studio C++ build tools | MSVC 14.x + Windows SDK | Required by Tauri |
| WebView2 | Evergreen | Present on Windows 11 |
| PostgreSQL | 16 | Provided without admin rights by the `pgserver` wheel (dev only), or any PostgreSQL 16 server |

Docker is not required for development.

### Paths containing `&`

This repository may live in a folder such as `Electronics & Embedded Projects`. `cmd.exe` treats `&` as a command separator, which breaks npm's `.cmd` shims (`npx`, `node_modules/.bin/*.cmd`). All npm scripts therefore call tools via `node node_modules/<tool>/...`. Use `npm run <script>`, not `npx`.

## Backend

```powershell
cd backend
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -e ..\integrations\instruments -e ..\simulator -e ".[dev]" pgserver

# Local PostgreSQL on 127.0.0.1:55432 (data in .local/postgres, git-ignored)
.venv\Scripts\python ..\scripts\dev_postgres.py init     # first time
.venv\Scripts\python ..\scripts\dev_postgres.py start    # after a reboot

# Configuration: copy ..\.env.example to .env and fill in
.venv\Scripts\python -m app.cli generate-secrets          # JWT secret + encryption key
.venv\Scripts\python ..\scripts\dev_postgres.py url       # database URLs

.venv\Scripts\alembic upgrade head
.venv\Scripts\fwc-admin create-admin --username admin     # prompts for the password
.venv\Scripts\python ..\scripts\dev_seed.py               # optional: dev-admin, dev-tech, mock model
.venv\Scripts\uvicorn app.asgi:app --port 8000 --reload
```

API docs (development only): http://127.0.0.1:8000/docs

`dev_seed.py` writes generated passwords to `.local/dev-credentials.json` (git-ignored). It refuses to run in production.

## Desktop

```powershell
cd apps\desktop
npm ci
npm run dev          # UI only in a browser at http://127.0.0.1:1420 (no credential store)
npm run tauri:dev    # full desktop app
npm run tauri:build  # release build + NSIS and MSI installers in src-tauri\target\release\bundle
```

The backend URL defaults to `http://127.0.0.1:8000` and can be changed on the sign-in error screen or in Settings.

## Quality checks

```powershell
# repository root
backend\.venv\Scripts\ruff check .
# backend
.venv\Scripts\python -m pytest -q
$env:FWC_TEST_DATABASE_URL = "<postgres test url>"; .venv\Scripts\python -m pytest -q
.venv\Scripts\alembic check
# desktop
npm run lint; npm run typecheck; npm test; npm run build
# rust
cd src-tauri; cargo test; cargo clippy -- -D warnings
```

## Adding things

- **Database change**: edit models, `alembic revision --autogenerate -m "..."`, review, `alembic upgrade head`, `alembic check`, update `docs/DATABASE_SCHEMA.md`.
- **Tool**: input model in `ai/tools/arguments.py`, handler in `ai/tools/handlers/`, definition in `ai/tools/registry.py` with safety prerequisites, tests, docs.
- **Provider**: implement `AIProvider`, register in `ai/providers/registry.py`, unit tests with recorded/fake responses, an opt-in live smoke test.
- **UI text**: add keys to `src/i18n/locales/en.json` (and `ar.json` when translated).

## Listing dependency licences

```powershell
backend\.venv\Scripts\python -c "from importlib.metadata import distributions as d; [print(x.metadata['Name'], x.version, x.metadata.get('License-Expression') or x.metadata.get('License','')[:40]) for x in d()]"
```
