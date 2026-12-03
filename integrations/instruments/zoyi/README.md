# ZOYI ZT-703S - research notes

Status: research. No driver, no claimed capabilities, no firmware changes.

## Questions to answer before implementing a driver

1. Hardware revision(s) in hand and how to identify them.
2. Whether the stock firmware exposes any live data interface (USB CDC, HID, UART test pads, Bluetooth) and in which modes (multimeter, oscilloscope).
3. Whether third-party firmware is required; if so its licence, supported revisions, flashing and recovery procedure, and risk of bricking.
4. Which measurements can be read remotely, which can be configured remotely (function, range), and with what latency and resolution.
5. Accuracy against a reference meter on isolated low-voltage test circuits.

## Reference projects (no code incorporated)

| Project | Licence | Note |
|---|---|---|
| bve/OpenOSC | GPL-3.0 | Alternative firmware research. GPL-3.0: code must not be copied into FixWithClicks without an explicit licensing decision. |
| Fyfar/multimeter-live | MIT | Live multimeter reading research. |
| Fyfar/openosc-panel | MIT | Host-side panel research. |

Flashing or modifying instrument firmware requires explicit approval from the project owner after the above is established.
