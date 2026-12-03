# Hardware bridge (planned, Phase 3)

A local service on the technician's computer that owns USB/serial instrument access. The remote backend can never reach local USB devices, so physical instruments will be connected through this bridge.

## Responsibilities

- Device discovery (USB serial, later LAN/ESP32 nodes) and driver selection.
- Running `fwc_instruments` drivers locally over `Transport` implementations.
- Executing only acquisitions that correspond to a pending backend measurement request, then returning readings labelled `real_instrument` with identity and raw response.
- Safety interlocks reported by hardware nodes (see `protocols/hardware-communication`).

## Open decisions

Language and packaging (a Python sidecar using `fwc_instruments` vs. a Rust sidecar bundled with Tauri), the local authentication channel between the desktop app and the bridge, and code-signing. These will be recorded as ADRs.

## Status

Not implemented. No hardware integration is claimed.
