# Third-party components and licences

Licences below were read from installed package metadata on 2026-11-28 (Python: `importlib.metadata`; npm: `package.json`; Rust: crate metadata). Re-check when versions change. FixWithClicks itself has **no licence selected yet**.

## Backend runtime (Python)

| Package | Version | Licence |
|---|---|---|
| fastapi | 0.165.0 | MIT |
| uvicorn | 0.54.0 | BSD-3-Clause |
| pydantic | 2.14.4 | MIT |
| pydantic-settings | 2.16.3 | MIT |
| SQLAlchemy | 2.1.9 | MIT |
| asyncpg | 0.32.0 | Apache-2.0 |
| alembic | 1.20.1 | MIT |
| argon2-cffi | 25.1.0 | MIT |
| PyJWT | 2.15.1 | MIT |
| cryptography | 50.0.2 | Apache-2.0 OR BSD-3-Clause |
| google-genai | 3.6.1 | Apache-2.0 |
| anthropic | 1.17.0 | MIT |
| httpx | 0.29.0 | BSD-3-Clause |

Transitive dependencies are covered by their own metadata; run `pip-licenses` (or the snippet in `docs/DEVELOPMENT.md`) for a full list before a release.

## Development and test tools (Python)

| Package | Version | Licence | Note |
|---|---|---|---|
| pytest | 9.2.0 | MIT | |
| pytest-asyncio | 1.5.0 | Apache-2.0 | |
| aiosqlite | 0.22.1 | MIT | |
| ruff | 0.17.6 | MIT | |
| mypy | 2.4.1 | MIT | |
| pgserver | 0.1.4 | Apache-2.0 | Bundles PostgreSQL 16.2 binaries (PostgreSQL License). Development only. |

## Desktop (npm)

| Package | Version | Licence |
|---|---|---|
| react, react-dom | 19.3.1 | MIT |
| @tanstack/react-query | 5.108.4 | MIT |
| react-router | 8.5.3 | MIT |
| zustand | 5.1.0 | MIT |
| i18next / react-i18next | 27.2.10 / 18.0.3 | MIT |
| lucide-react | 1.82.0 | ISC |
| clsx | 2.1.1 | MIT |
| @tauri-apps/api, @tauri-apps/cli | 2.12.x | Apache-2.0 OR MIT |
| @fontsource-variable/inter | 5.3.0 | OFL-1.1 (font: Inter) |
| @fontsource-variable/jetbrains-mono | 5.3.0 | OFL-1.1 (font: JetBrains Mono) |
| tailwindcss, @tailwindcss/vite | 4.3.5 | MIT |
| vite | 8.4.0 | MIT |
| @vitejs/plugin-react | 6.3.0 | MIT |
| typescript | 6.0.3 | Apache-2.0 |
| vitest | 5.1.2 | MIT |
| @testing-library/* | various | MIT |
| eslint, typescript-eslint, eslint-plugin-react-hooks | various | MIT |
| jsdom | 31.0.1 | MIT |

## Desktop shell (Rust crates)

| Crate | Licence |
|---|---|
| tauri, tauri-build, tauri-plugin-dialog | Apache-2.0 OR MIT |
| keyring | Apache-2.0 OR MIT |
| serde, serde_json | Apache-2.0 OR MIT |

The full crate tree is in `apps/desktop/src-tauri/Cargo.lock`; use `cargo about` or `cargo license` before distributing installers.

## Deployment images

| Image | Licence |
|---|---|
| python:3.12-slim | PSF licence + Debian packages |
| postgres:16-alpine | PostgreSQL License + Alpine packages |

## Referenced research projects (no code incorporated)

| Repository | Licence (GitHub, 2026-11-28) | Status in FixWithClicks |
|---|---|---|
| https://github.com/bve/OpenOSC | GPL-3.0 | Research reference only. Copying its code into this repository would require GPL-3.0 compliance for the combined work; do not incorporate without an explicit licensing decision by the owner. |
| https://github.com/Fyfar/multimeter-live | MIT | Research reference only. MIT-compatible; preserve the copyright notice if code is ever reused. |
| https://github.com/Fyfar/openosc-panel | MIT | Research reference only. Same as above. |

## Component data sources

Component records in `backend/app/components/data/` cite manufacturer datasheets (Texas Instruments SLRS027, SCLS081, SNOSBT0; Songle SRD series). Values are short factual transcriptions with source references and are marked `unverified_transcription` until checked.
