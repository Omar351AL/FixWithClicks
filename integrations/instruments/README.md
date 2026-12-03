# fwc_instruments

Dependency-free instrument abstraction used by the backend, the simulator and (later) the hardware bridge.

| Module | Contents |
|---|---|
| `base/types.py` | `MeasurementFunction`, `SourceType`, `ProbePoint` (validated designator/pin), `MeasurementRequest`, `Reading` (value, unit, display, overload, range, uncertainty, raw response), `InstrumentIdentity`, `InstrumentCapabilities`, `InstrumentStatus` |
| `base/instrument.py` | `Instrument` ABC: identity, capabilities, status, connect, disconnect, acquire (with capability and connection checks), cancel |
| `base/errors.py` | Normalised instrument errors |
| `transports/base.py` | `Transport` ABC and kinds (in-process, serial, USB, Wi-Fi, HTTP, MQTT) |
| `transports/loopback.py` | In-memory transport for protocol-parser tests |

Rules for drivers: declare only genuine capabilities, label every reading with the right source type, raise these errors instead of transport exceptions, never block forever.

Test: `pytest` in this directory. Install: `pip install -e .`.
