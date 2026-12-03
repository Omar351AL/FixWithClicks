# fwc_simulator

Board and instrument simulator used to test the full diagnostic workflow without hardware. Readings are always labelled `simulated`.

| Module | Contents |
|---|---|
| `circuits/board.py` | Netlist types, probe-to-node resolution, pin isolation, public board documentation |
| `circuits/rb4.py` | FWC-RB4 relay-driver board definition |
| `circuits/rb4_model.py` | Electrical model: energised voltages, resistive network, diode test |
| `circuits/resistive_network.py` | Nodal-analysis two-terminal resistance |
| `scenarios/model.py`, `scenarios/catalog.py` | `Scenario` (public view + hidden `FaultSpec`) and the 8 built-in scenarios |
| `instruments/simulated_multimeter.py` | `SimulatedMultimeter` implementing `fwc_instruments.Instrument` |
| `instruments/dmm_display.py` | 6000-count display, ranges, OL |
| `state.py` | Physical state changed by technician actions (power, isolated pins, replaced parts) |

Details, assumptions and the scenario table: [docs/SIMULATOR.md](../docs/SIMULATOR.md). Tests: `pytest` in this directory (physics and hidden-fault leakage).
