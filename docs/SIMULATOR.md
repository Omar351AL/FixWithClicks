# Simulator

Package: `simulator/fwc_simulator`. Every reading it produces is labelled `simulated`.

## FWC-RB4 board

A FixWithClicks reference design (not a commercial product): 12 V input J1, fuse F1 (1 A), 4.7 kOhm bleeder R9, LM7805 regulator U2 (+5 V), control header J2 (CTRL1-4 with 10 kOhm pull-downs R1-R4, EN pulled up by R5), 74HC08 AND gate U3 (DRVn = CTRLn AND EN), ULN2003A driver U1 (outputs pins 16/15/14/13), relays K1-K4 (400 Ohm 12 V coils) between +12 V and OUTn, 100 nF capacitors C7-C10 from OUTn to ground, test points TP1 (GND), TP2 (+12 V), TP3 (+5 V). The full netlist is in `circuits/rb4.py` and is given to the model as board documentation.

## Electrical model

- **Energised**: behavioural node voltages derived from the circuit and active faults (`circuits/rb4_model.py`).
- **De-energised**: ohmmeter readings by nodal analysis of the resistive network (`circuits/resistive_network.py`); diode test combines junction drops (ULN2003A clamp and substrate diodes, 74HC08 protection diodes) with the 1 mA test current through resistive paths.
- **Technician actions** change a persisted physical state: power on/off, lift (isolate) pins, restore pins, replace components (clears that part's fault).
- **Noise and tolerances**: seeded by scenario and measurement sequence, so runs are reproducible. Display follows a 6000-count meter with auto-ranging and OL.

Documented simplifications: 74HC08 outputs low below its 2 V supply minimum (no back-powering through input diodes); Vce(sat) = 0.62 V + 4 Ohm x Ic (simulator approximation, about 0.74 V at 30 mA); U2 output-to-ground modelled as 5 kOhm unpowered; capacitor charging during ohm measurements ignored; pin isolation changes energised voltages only for the parts listed in the module docstring.

## Scenarios

Titles are symptom-based; several share a symptom so measurements must decide.

| Id | Title | Hidden fault (test assertions only) |
|---|---|---|
| RB4-S01 | Load on K1 does not operate | None - board healthy; fault outside the board (cannot be identified from board measurements) |
| RB4-S02 | K1 never clicks (A) | ULN2003A channel 1 output open |
| RB4-S03 | K1 never clicks (B) | Control signal missing at J2 (controller or harness; cannot be separated from board measurements) |
| RB4-S04 | K1 never clicks (C) | K1 coil open |
| RB4-S05 | No relay operates (A) | F1 open |
| RB4-S06 | K1 stays energised | C7 shorted (external to U1; needs pin isolation to prove) |
| RB4-S07 | No relay operates (B) | U2 regulator output collapsed (0.85 V) |
| RB4-S08 | K1 never clicks (D) | 74HC08 gate 1 output stuck low |

The table is documentation for developers. Fault definitions are never sent to models or the UI (`Scenario.public_view()`), and the expected outcomes used by tests live in the test suites, separate from the scenario definitions.

## Using it

- In the desktop app choose "Simulator" when creating a session and pick a scenario.
- In code: `SimulatedMultimeter(get_scenario("RB4-S04"), PhysicalState(powered=False))` and `await dmm.acquire(MeasurementRequest(...))`.
- Tests: `simulator/tests/test_rb4_scenarios.py` (physics), `backend/tests/integration/test_diagnostic_workflow.py` (end-to-end with the mock provider).
