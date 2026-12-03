# Diagnostic evaluation

Purpose: measure how well a provider/model diagnoses the simulator scenarios, separately from unit correctness.

## Method

1. Configure the provider under test (administrator UI or API) and make it the session's model.
2. For each scenario in the catalogue, create a simulated session from the scenario's public view, start it, and answer every technician request with the default answer (confirm probes and actions, accept the conclusion). `backend/tests/helpers.py::drive_to_end` implements this driver.
3. Score against the expected outcomes kept in `backend/tests/integration/test_diagnostic_workflow.py` (`EXPECTED`): final status, diagnosis outcome, faulty component; also record model turns, tool calls, rejections, tokens and duration.
4. Report results per provider and model, clearly labelled (mock, simulated, live).

## Current results

| Provider | Scenarios passed | Notes |
|---|---|---|
| Deterministic mock | 8 / 8 | Fixed procedure; validates the pipeline, not intelligence |
| Gemini | Not run | Requires the owner's API key |
