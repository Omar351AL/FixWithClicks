# Diagnostic engine

## Session states

Defined in `backend/app/sessions/state_machine.py`. Only listed transitions are legal; model text never sets the status.

| Status | Meaning |
|---|---|
| CREATED | Session exists; not started |
| ANALYZING | A model call is in progress |
| EXECUTING_TOOL | The system is processing a tool invocation |
| WAITING_FOR_TECHNICIAN | A physical action, probe placement, question or verification is pending |
| WAITING_FOR_MEASUREMENT | A manual reading must be entered |
| REVIEWING_RESULTS | The model asked to complete; the technician reviews the conclusion |
| PAUSED | Stopped by the technician, a budget, repeated text-only turns, or a restart |
| FAILED | A provider or internal error stopped the session; resume retries |
| COMPLETED / INCONCLUSIVE / CANCELLED | Terminal |

Every non-terminal state can move to PAUSED, FAILED (where meaningful) and CANCELLED. Resume derives the correct state from persisted data (pending request, open invocations, or a new model turn).

Session `stage` (intake, investigation, conclusion, verification, closed) is informational and updated by tool handlers.

## Orchestrator loop

`backend/app/ai/orchestration/orchestrator.py`. Each step commits before the next:

1. Run the next `pending` or `awaiting_resume` invocation (ordered by turn, then call index).
2. If all invocations of the turn are resolved and unreported, append one tool-result message.
3. Otherwise check budgets and call the model.

Budgets (administrator policy): model turns, tool calls, tokens, consecutive text-only turns. Exceeding one pauses the session with a clear reason. Retries apply only to retryable provider errors with exponential back-off. Fallback to another configuration is off by default and only used when explicitly enabled.

Concurrency: one runner task per session in the process; the session row has an optimistic `version` column so API changes (pause, cancel, answers) and the orchestrator can never overwrite each other silently. A provider response that arrives after the session was paused or cancelled is discarded.

Recovery: on start-up, sessions found ANALYZING or EXECUTING_TOOL are set to PAUSED ("interrupted by a server restart"). Nothing physical is repeated automatically; the technician resumes.

Duplicate protection: technician requests can be answered once (409 afterwards); invocations are unique per (session, turn, call index); identical measurements in an unchanged circuit state are rejected unless the model gives `repeat_reason`.

## Tools

Registry: `backend/app/ai/tools/registry.py` (`GET /api/v1/tools` lists all with availability).

Implemented (19): `measure_voltage`, `measure_resistance`, `test_continuity`, `test_diode`, `request_technician_action`, `request_confirmation`, `request_component_marking`, `request_board_information`, `get_board_documentation`, `get_component_information`, `get_pinout`, `get_measurement_history`, `get_instrument_capabilities`, `record_observation`, `update_hypothesis`, `submit_diagnosis`, `recommend_repair`, `request_verification`, `complete_session`.

Registered as unavailable (25), never offered to a model: current/capacitance/frequency/impedance measurement, waveform capture/analysis, signal generation and stimulus, logic capture and protocol decoding, IC pin scanning, V-I signatures, datasheet retrieval and document search, PCB image inspection, reference comparison, photo requests, stand-alone probe placement, UART/I2C/SPI/CAN, debug interfaces, processor state, boundary scan.

Measurement tools are offered only if the session's instrument declares the function.

### Two-phase execution

Tools that need a person return `NeedsTechnician`; the session waits. After the answer, the handler's `resume` runs. Measurement tools: phase 1 = probe placement instruction (simulated instrument) or measure-and-type instruction (manual entry); phase 2 = acquisition and recording.

## Safety rules (code-enforced)

| Rule | Enforced in |
|---|---|
| Resistance, continuity and diode tests require technician-confirmed de-energised circuit | measurement handler |
| Pin isolation/restoration and component replacement require de-energised board | technician action handler |
| Requested function must be declared by the instrument; instrument must be connected | measurement handler |
| Probe locations must exist on the documented board (simulated boards) | measurement and action handlers |
| No identical repeat without reason in unchanged circuit state | measurement handler |
| Diagnosis must exist before completion | complete_session handler |
| Active stimulus disabled | registry (tools unavailable) |
| Arguments strictly validated; no free-form commands executed | executor (Pydantic `extra="forbid"`, patterns, length limits) |

Power state changes only when the technician confirms `connect_power` / `disconnect_power`.

## Evidence model

Observations and diagnosis evidence carry a `basis`: `observed` (measurement), `confirmed_fact`, or `interpretation` (model inference). Faulty components are `confirmed` or `suspected`; `fault_confirmed` requires at least one confirmed component and a root cause. Diagnoses also list alternative explanations and remaining uncertainties. Hidden model reasoning is never requested or stored; only observable content is kept.

## Prompts

`backend/app/ai/prompts/diagnostic/v1.md`, version `diagnostic-v1`. The version is stored on the session at start and used for the whole session.
