# Product requirements (first milestone)

Status legend: Done = implemented and tested; Partial = implemented with stated gaps; Not started.

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | Native Windows desktop app (no browser needed) | Partial | Tauri 2 app implemented; installer build verification in PROGRESS.md |
| 2 | Professional engineering UI, dark and light themes | Done | Design system documented in DESIGN_SYSTEM.md |
| 3 | Backend API with PostgreSQL and migrations | Done | FastAPI, Alembic, tests on PostgreSQL 16 |
| 4 | Authentication, roles, secure admin bootstrap | Done | CLI bootstrap, Argon2id, rotating refresh tokens, RBAC, audit |
| 5 | Administrator model management | Done | CRUD, encrypted keys, default, test, discovery, history, usage, errors, budgets, fallback |
| 6 | Functional Gemini provider | Partial | Implemented with official SDK; not yet verified against a live key |
| 7 | Deterministic mock provider | Done | Drives all 8 scenarios end to end |
| 8 | Instrument simulation | Done | FWC-RB4, 8 scenarios, simulated DMM |
| 9 | Session creation and tool-based execution | Done | 19 tools, strict validation, safety rules |
| 10 | Manual measurement input | Done | Units normalised, original reading preserved |
| 11 | Measurement history | Done | Structured records with source labels |
| 12 | Technician confirmation workflow | Done | Single-use requests, decline with reason |
| 13 | Event timeline (live) | Done | Persisted events + WebSocket |
| 14 | Session completion with technician review | Done | |
| 15 | Structured report + export | Done | JSON/Markdown, desktop save dialog |
| 16 | Session recovery | Done | Restart pauses; resume restores state |
| 17 | Cancellation and pause | Done | |
| 18 | Internationalisation foundation | Partial | English complete; Arabic partial; RTL supported |
| 19 | Automated tests | Done | See TESTING_STRATEGY.md |
| 20 | Documentation | Done | Directory READMEs, docs/, ADRs |
| 21 | Real instrument integration | Not started | Phase 3 |
| 22 | MCP adapter | Not started | Design in integrations/mcp |
| 23 | Server deployment | Not started | Artefacts ready; hostname and approval pending |
