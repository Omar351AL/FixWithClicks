# Roadmap

| Phase | Theme | Status |
|---|---|---|
| 0 | Engineering foundation: repo, docs, design system, tooling, tests, CI, ADRs | Done |
| 1 | Functional software core: backend, auth, AI providers, sessions, tools, orchestrator, simulator, manual entry, events | Done (Gemini verified live on the simulator, 7/8 scenarios) |
| 2 | Professional desktop application | Mostly done (installer verification and UI E2E automation pending) |
| 3 | Real hardware integration: hardware bridge, device discovery, serial/USB transports, ZOYI ZT-703S research and driver, ESP32 support, accuracy validation | Next |
| 4 | Practical diagnostic validation on real isolated low-voltage boards: accuracy, time, false positives, missed faults, uncertainty | Planned |
| 5 | Custom hardware: IC clips, switching matrices, multi-pin measurement, protection, calibration, ESP32 firmware | Planned |
| 6 | Advanced diagnostics: logic and waveform analysis, datasheet ingestion, schematic analysis, analog signatures, JTAG/SWD/UART, thermal and microscope | Planned |
| 7 | Multi-provider and multi-agent: Claude, OpenAI, others; role-based models; verification agent; cost policies; cross-model evaluation | Started (Claude, OpenAI and OpenAI-compatible adapters implemented; live verification and multi-agent work pending) |

## Near-term backlog

1. Owner's hands-on test of the desktop app against production; installer build when approved.
2. Reduce tokens per model turn and encourage parallel tool calls (free tiers are small).
3. Keep the production deployment updated and monitored (deployed 2026-12-03, daily backups).
4. UI end-to-end automation (Tauri WebDriver or Playwright against the web build).
5. Complete the Arabic translation and RTL review.
6. MCP adapter (read-only session and registry tools first).
7. Hardware bridge skeleton with serial transport and device discovery.
