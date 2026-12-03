# Hardware architecture

## Principles

- Use existing commercial instruments where practical; do not rebuild multimeters or oscilloscopes.
- Drivers declare only capabilities they genuinely support. A meter that only streams readings is never presented as remotely controllable.
- The backend cannot reach USB devices on the technician's PC. Local instruments are reached through a desktop-side hardware bridge.
- No instrument firmware is flashed or modified without an established hardware revision, recovery procedure, risk assessment and explicit owner approval.
- First real-hardware experiments use isolated, low-voltage circuits only.

## Layers

```
Instrument driver (fwc_instruments.Instrument)
  identity / capabilities / status / connect / disconnect / acquire / cancel
        |
Transport (fwc_instruments.transports.Transport)
  in-process | serial | USB | Wi-Fi | HTTP | MQTT
        |
Physical device (meter, scope, ESP32 bridge, switching matrix)
```

Implemented today: the contracts, a loopback transport for protocol tests, the simulated multimeter (in-process) and manual entry. Nothing talks to real hardware yet.

## Planned hardware bridge (Phase 3)

A small local service on the technician's computer (`apps/hardware-bridge`), started by the desktop app:

1. Discovers instruments on USB/serial (and later ESP32 bridges on the LAN).
2. Runs drivers locally and exposes readings to the desktop app over a local, authenticated channel.
3. The desktop forwards readings to the backend with `source_type = real_instrument`, the instrument identity and the raw response, tied to the pending measurement request id, so the backend's validation and audit path is unchanged.

The orchestrator remains the only component that decides which measurement to take; the bridge only executes validated requests.

## ZOYI ZT-703S (candidate instrument)

Status: research. Listed in the instrument registry with `driver_status = not_implemented` and no claimed functions. Open questions to answer before writing a driver: which interface the stock firmware exposes (if any) for live readings, whether third-party firmware is required, hardware revision differences, recovery procedure, measurement accuracy against a reference meter. Reference projects and their licences are listed in [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) (OpenOSC is GPL-3.0; the Fyfar projects are MIT). No code has been taken from them.

## ESP32 / ESP32-S3 (future)

Possible roles: reading instruments that expose UART/BLE data, forwarding readings over Wi-Fi, driving switching matrices and IC test clips, executing instrument-specific control. A versioned message protocol is drafted in [../protocols/hardware-communication](../protocols/hardware-communication/README.md). No firmware exists yet by design.

## IC and processor diagnostics (long term)

Multi-pin clips, electronic pin selection, analog signature analysis, logic analysis, JTAG/SWD/UART/SPI/I2C. Diagnostic conclusions must acknowledge that in-circuit ICs cannot always be isolated, BGA pins may be inaccessible, debug ports may be disabled, and successful communication does not prove complete processor health.
