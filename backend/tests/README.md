# backend tests

| Folder | Contents |
|---|---|
| `unit/` | Security primitives, state machine, tool schemas and argument validation, Gemini conversion and error normalisation |
| `integration/` | API-level tests through an in-process ASGI client: authentication, RBAC, administration, model management and secret protection, the 8 simulated scenarios end to end, safety rejections, manual entry, lifecycle controls, recovery, budgets, provider failures, isolation |
| `live/` | Opt-in real Gemini smoke test (skipped without `FWC_LIVE_GEMINI_API_KEY` and `FWC_LIVE_GEMINI_MODEL`) |

`conftest.py` creates a fresh schema per test (SQLite by default, PostgreSQL when `FWC_TEST_DATABASE_URL` is set). `helpers.py` contains a technician driver that answers requests until a session closes.
