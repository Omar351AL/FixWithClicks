# tests

Test suites live next to the code they test:

| Suite | Location |
|---|---|
| Instrument contracts | `integrations/instruments/tests` |
| Simulator physics | `simulator/tests` |
| Backend unit, integration (API end to end), live | `backend/tests` |
| Desktop UI | `apps/desktop/src/**/*.test.ts(x)` |
| Rust shell | `apps/desktop/src-tauri` (`cargo test`) |

This folder holds cross-cutting material: `diagnostic-evaluation/` (how to score AI providers against the scenario catalogue). UI end-to-end automation of the packaged app is planned (`end-to-end/`, not yet created). Strategy: [docs/TESTING_STRATEGY.md](../docs/TESTING_STRATEGY.md).
