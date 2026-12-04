# Desktop application

Tauri 2 desktop workstation for FixWithClicks: React 19 + TypeScript (strict) + Vite + Tailwind CSS 4 UI, with a minimal Rust shell.

## Structure

| Path | Purpose |
|---|---|
| `src/app/` | App root, router (hash routing), providers, application shell (navigation, status bar) |
| `src/design-system/` | Presentation-only components and tokens (see docs/DESIGN_SYSTEM.md) |
| `src/components/` | Shared domain components (status badges, source tags, probe chips) |
| `src/features/<area>/` | One folder per section: authentication, overview, sessions, diagnostics, instruments, component-library, reports, administration, settings |
| `src/services/` | API client, auth store, TanStack Query hooks, preferences, secure storage, file export |
| `src/hooks/` | Cross-feature hooks (live session events over WebSocket) |
| `src/i18n/` | i18next setup and locales (English complete, Arabic partial) |
| `src/types/` | Types mirroring the backend API |
| `src/utilities/` | Formatting helpers |
| `src/test/` | Vitest setup and test utilities |
| `src-tauri/` | Rust shell, Tauri configuration, icons, capabilities |

## Commands

Scripts call tools through `node node_modules/...` because npm's Windows shims break on paths containing `&` (ADR 0008).

| Command | Purpose |
|---|---|
| `npm ci` | Install exact dependencies |
| `npm run dev` | UI in a browser at http://127.0.0.1:1420 against the local backend (no OS credential store) |
| `npm run tauri:dev` | Desktop app against the **local** backend (`http://127.0.0.1:8000`) |
| `npm run tauri:dev:prod` | Desktop app (development build) against the **production** API |
| `npm run tauri:build` | Release build with NSIS and MSI installers |
| `npm run lint` / `npm run typecheck` / `npm test` / `npm run build` | Quality checks |

## Interaction with the backend

All data comes from the FastAPI backend (`/api/v1`). The default backend URL comes from the Vite mode: `.env.development` (Local, `http://127.0.0.1:8000`) or `.env.production` (Production, `https://fixwithclicks.omaralabed.com`; also used by release builds). Preferences are stored per mode, so local and production settings never mix, and the status bar shows which environment is in use. The URL can still be changed in Settings. Hardware (USB/serial) stays on the technician's machine; only the API is remote. Live session events use the WebSocket `/api/v1/ws/sessions/{id}` with first-message authentication; the UI falls back to polling when the socket is down.

## Status

Implemented: sign-in and connection gate, overview, sessions list and creation, diagnostic workspace (instructions per request kind, manual entry, measurements, timeline, hypotheses, diagnosis, notes), reports with export, instruments, component library, administration (models, users, policy, audit, tool registry), settings, dark/light themes.

Limitations: Arabic translation partial; no waveform viewer (no instrument supports it yet); UI end-to-end automation not yet in place.
