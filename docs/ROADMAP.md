# Roadmap

| Phase | Theme | Status |
|---|---|---|
| 0 | Engineering foundation: repo, docs, design system, tooling, tests, CI, ADRs | Done |
| 1 | Functional software core: backend, auth, AI providers, sessions, tools, orchestrator, simulator, manual entry, events | Done (Gemini live verification pending) |
| 2 | Professional desktop application | Mostly done (installer verification and UI E2E automation pending) |
| 3 | Real hardware integration: hardware bridge, device discovery, serial/USB transports, ZOYI ZT-703S research and driver, ESP32 support, accuracy validation | Next |
| 4 | Practical diagnostic validation on real isolated low-voltage boards: accuracy, time, false positives, missed faults, uncertainty | Planned |
| 5 | Custom hardware: IC clips, switching matrices, multi-pin measurement, protection, calibration, ESP32 firmware | Planned |
| 6 | Advanced diagnostics: logic and waveform analysis, datasheet ingestion, schematic analysis, analog signatures, JTAG/SWD/UART, thermal and microscope | Planned |
| 7 | Multi-provider and multi-agent: Claude, OpenAI, others; role-based models; verification agent; cost policies; cross-model evaluation | Planned |

## Near-term backlog

1. Verify Gemini end to end with the owner's key (opt-in live test, then a full simulated session).
2. Deploy the backend to the `ems` server once the hostname is confirmed and the reverse-proxy change is approved.
3. UI end-to-end automation (Tauri WebDriver or Playwright against the web build).
4. Complete the Arabic translation and RTL review.
5. MCP adapter (read-only session and registry tools first).
6. Hardware bridge skeleton with serial transport and device discovery.
