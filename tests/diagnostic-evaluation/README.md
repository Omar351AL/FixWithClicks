# Diagnostic evaluation

Purpose: measure how well a provider/model diagnoses the simulator scenarios, separately from unit correctness.

## Method

1. Configure the provider under test (administrator UI or API) and make it the session's model.
2. For each scenario in the catalogue, create a simulated session from the scenario's public view, start it, and answer every technician request with the default answer (confirm probes and actions, decline yes/no questions the scripted technician cannot observe, accept the conclusion). `backend/tests/helpers.py::drive_to_end` implements this driver for the test-suite; [`scripts/evaluate_scenarios.py`](../../scripts/evaluate_scenarios.py) does the same against a deployed API over HTTPS and writes a JSON result file.
3. Score against the expected outcomes kept in `backend/tests/integration/test_diagnostic_workflow.py` (`EXPECTED`): final status, diagnosis outcome, faulty component; also record model turns, tool calls, rejections, tokens and duration.
4. Report results per provider and model, clearly labelled (mock, simulated, live).

## Current results

| Provider / model | Result | Notes |
|---|---|---|
| Deterministic mock | 8 / 8 | Fixed procedure; validates the pipeline, not intelligence |
| Gemini `gemini-3.5-flash-lite` (free tier), production, 2026-12-04 | **7 / 8 correct, 1 incorrect** (final runs) | Details below |
| Gemini `gemini-3.6-flash` (free tier) | Not completed | Free tier allows 20 requests per day for this model; RB4-S06 was on the right track (C7 isolated, marked supported) when the daily quota ran out |
| Gemini `gemini-3.8-flash` | Not run | Requests timed out ("high demand") at test time |

### Gemini 3.5 Flash-Lite, simulated FWC-RB4 board (production API, 2026-12-04)

Final run per scenario. Tokens are input / output for the whole session. "Invalid args" counts tool calls rejected by schema validation (the model corrected each on its next turn). No measurement was repeated in any session, no malformed tool call occurred and no session failed on a provider error.

| Scenario | Expected | Result | Diagnosis | Measurements | Model turns | Technician requests | Invalid args | Safety rejections | Tokens | Time |
|---|---|---|---|---|---|---|---|---|---|---|
| RB4-S01 | No board fault (fault outside the board) | Incorrect | K1 contacts (fault confirmed) | 15 | 33 | 25 | 1 | 1 | 463,925 / 4,278 | 142 s |
| RB4-S02 | U1 channel 1 output open | Correct | U1 | 6 | 18 | 9 | 0 | 0 | 229,781 / 2,924 | 76 s |
| RB4-S03 | No board fault (signal missing upstream) | Correct | No fault found | 6 | 22 | 11 | 1 | 0 | 284,963 / 3,086 | 116 s |
| RB4-S04 | K1 coil open | Correct | K1 | 6 | 26 | 9 | 1 | 0 | 334,812 / 2,627 | 125 s |
| RB4-S05 | F1 open | Correct | F1 | 5 | 15 | 10 | 1 | 0 | 194,894 / 2,789 | 37 s |
| RB4-S06 | C7 shorted | Correct | C7 | 6 | 24 | 14 | 1 | 0 | 316,237 / 3,094 | 123 s |
| RB4-S07 | U2 (LM7805) output collapsed | Correct | U2 | 5 | 17 | 8 | 1 | 0 | 213,053 / 2,574 | 153 s |
| RB4-S08 | U3 gate 1 stuck low | Correct | U3 | 10 | 20 | 12 | 0 | 0 | 258,512 / 2,420 | 102 s |

Findings:

- **RB4-S01 (incorrect)**: the safety rule correctly refused a resistance test while powered; the model then measured K1's COM-NO contacts with the board de-energised and read the expected open circuit as "contacts fail to close when energised". A reasoning error by the model, not a system fault.
- **First runs of RB4-S01 and RB4-S03 stopped at the 400,000-token session budget** (30 turns, no diagnosis). This model makes one tool call per turn and the whole context is resent each turn (about 13,000 input tokens per turn), so long investigations reach the budget. The re-runs above used a temporary budget of 1,000,000; the production policy was restored to 400,000 afterwards. Administrators can change it under Administration > Session policy.
- **Harness defect found and fixed**: the scripted technician first answered "yes" to every confirmation and told the model in RB4-S03 that the external controller was driving CH1, which is false in that scenario; it now declines questions it cannot observe.
- **Invalid arguments**: the lite model sometimes adds schema keywords or invented fields (`maxItems`, `search_terms`, `os`) to tool arguments; validation rejects them and the model retries correctly.
- **Provider behaviour**: 266 diagnosis calls to `gemini-3.5-flash-lite`: 235 succeeded, 10 hit the per-minute rate limit and 21 returned a temporary server-side "unavailable" error (5xx); all were retried successfully. With `gemini-3.6-flash`, the free tier's 20 requests per day were used up during the first session. These findings led to rate-limit-aware retries and non-retryable daily-quota errors.
- **Hidden answers**: the model receives only the scenario's public view and board documentation (enforced by `test_model_context_never_contains_hidden_fault`). Its wrong conclusion in RB4-S01 and its wrong intermediate hypotheses are consistent with it not seeing the answers.

All results are from the simulator: they say nothing about accuracy on real hardware.
