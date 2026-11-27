"""Deterministic mock provider for automated tests and offline demonstrations.

This is NOT an AI model. It is a fixed troubleshooting procedure for the documented
FWC-RB4 board that decides its next tool call only from information a real model would
also see: the session context (symptoms + board documentation) and previous tool
results. It never reads simulator fault definitions.

It exists so the complete workflow (tool calls, technician requests, simulated
measurements, diagnosis, report) can be tested without paid API access.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from app.ai.providers.base import (
    AIProvider,
    ConnectionTestResult,
    GenerationRequest,
    GenerationResponse,
    MessageRole,
    ModelInfo,
    ProviderCapability,
    ToolCall,
    Usage,
)

MOCK_MODEL_ID = "fwc-mock-diagnostician-1"

_ULN_OUT = {1: "16", 2: "15", 3: "14", 4: "13"}
_GATE_OUT = {1: "3", 2: "6", 3: "8", 4: "11"}
_GATE_EN = {1: "2", 2: "5", 3: "10", 4: "13"}
_VOLT = "measure_voltage"
_OHM = "measure_resistance"
_BOARD_CHANGING = {"isolate_pin", "restore_pin", "replace_component"}


@dataclass(frozen=True, slots=True)
class _Reading:
    value: float | None
    overload: bool
    measurement_id: str


class _Issue(Exception):
    def __init__(self, calls: list[tuple[str, dict[str, Any]]]) -> None:
        self.calls = calls


def _probe(ref: str, label: str | None = None) -> dict[str, Any]:
    designator, _, pin = ref.partition(".")
    out: dict[str, Any] = {"designator": designator}
    if pin:
        out["pin"] = pin
    if label:
        out["label"] = label
    return out


def _extract_context(text: str) -> dict[str, Any]:
    match = re.search(r"```json\s*(\{.*\})\s*```", text, re.S)
    if not match:
        return {}
    try:
        data: dict[str, Any] = json.loads(match.group(1))
    except json.JSONDecodeError:
        return {}
    return data


class _Procedure:
    def __init__(self, request: GenerationRequest) -> None:
        self.context: dict[str, Any] = {}
        self.power = "unknown"
        self.measurements: list[tuple[tuple[str, str, str], int, dict[str, Any]]] = []
        self.actions: list[tuple[str, str | None, dict[str, Any]]] = []
        self.answers: list[tuple[str, dict[str, Any]]] = []
        self.continue_requested = False
        self.turn = sum(1 for m in request.messages if m.role is MessageRole.ASSISTANT)
        calls: dict[str, ToolCall] = {}
        phase = 0
        for msg in request.messages:
            if msg.role is MessageRole.USER and not self.context and msg.text:
                self.context = _extract_context(msg.text)
            for call in msg.tool_calls:
                calls[call.call_id] = call
            for result in msg.tool_results:
                call = calls.get(result.call_id)
                if call is None:
                    continue
                content = result.content
                args = call.arguments
                if call.name in (_VOLT, _OHM):
                    key = (
                        call.name,
                        _ref(args.get("positive_probe")),
                        _ref(args.get("negative_probe")),
                    )
                    self.measurements.append((key, phase, content))
                elif call.name == "request_technician_action":
                    if content.get("status") == "completed":
                        if content.get("power_state"):
                            self.power = content["power_state"]
                        if args.get("action_kind") in _BOARD_CHANGING:
                            phase += 1
                    self.actions.append((args.get("action_kind", ""), args.get("target"), content))
                elif call.name == "complete_session":
                    if content.get("status") == "continue_investigation":
                        self.continue_requested = True
                else:
                    self.answers.append((call.name, content))
        self.phase = phase

    # ------------------------------------------------------------------ helpers
    def _power_call(self, required: str) -> tuple[str, dict[str, Any]]:
        if required == "energized":
            return (
                "request_technician_action",
                {
                    "action_kind": "connect_power",
                    "instruction": "Connect the 12 V bench supply to J1 (pin 1 +12 V, pin 2 GND) "
                    "and switch it on. Leave the controller connected to J2.",
                    "reason": "Voltage measurements need the board powered.",
                },
            )
        return (
            "request_technician_action",
            {
                "action_kind": "disconnect_power",
                "instruction": "Switch off the bench supply and unplug it from J1. Wait a few "
                "seconds for the capacitors to discharge.",
                "reason": "Resistance measurements need a de-energised board.",
            },
        )

    def measure(self, tool: str, pos: str, neg: str, purpose: str, *, at_phase: int | None = None,
                label: str | None = None) -> _Reading:
        key = (tool, pos, neg)
        for k, phase, content in reversed(self.measurements):
            if k == key and (at_phase is None or phase == at_phase):
                if content.get("status") != "completed":
                    raise _Issue(self.finalize_inconclusive(
                        f"The measurement {pos} to {neg} could not be performed."))
                return _Reading(content.get("value"), bool(content.get("overload")),
                                str(content.get("measurement_id")))
        required = "energized" if tool == _VOLT else "de_energized"
        if self.power != required:
            raise _Issue([self._power_call(required)])
        raise _Issue([(tool, {
            "positive_probe": _probe(pos, label),
            "negative_probe": _probe(neg),
            "purpose": purpose,
        })])

    def act(self, kind: str, target: str, instruction: str, reason: str) -> None:
        for k, t, content in self.actions:
            if k == kind and (t or "").upper() == target.upper():
                if content.get("status") != "completed":
                    raise _Issue(self.finalize_inconclusive(
                        f"The technician could not perform {kind} on {target}."))
                return
        if self.power != "de_energized":
            raise _Issue([self._power_call("de_energized")])
        raise _Issue([("request_technician_action", {
            "action_kind": kind, "target": target, "instruction": instruction, "reason": reason,
        })])

    # ------------------------------------------------------------------ conclusions
    def finalize(
        self,
        *,
        outcome: str,
        summary: str,
        root_cause: str | None,
        confidence: str,
        components: list[dict[str, str]],
        evidence: list[tuple[str, str, list[_Reading]]],
        alternatives: list[str],
        uncertainties: list[str],
        repairs: list[dict[str, Any]],
        verification: list[str],
        hypothesis: tuple[str, str],
    ) -> list[tuple[str, dict[str, Any]]]:
        session_outcome = "completed" if outcome in ("fault_confirmed", "fault_suspected") else "inconclusive"
        ids = [r.measurement_id for _, _, rs in evidence for r in rs]
        return [
            ("update_hypothesis", {
                "key": "H1", "title": hypothesis[0],
                "status": "confirmed" if outcome == "fault_confirmed" else "supported",
                "likelihood": "high" if confidence == "high" else "medium",
                "rationale": hypothesis[1], "evidence_measurement_ids": ids[:20],
            }),
            ("submit_diagnosis", {
                "outcome": outcome, "summary": summary, "root_cause": root_cause,
                "confidence": confidence, "faulty_components": components,
                "supporting_evidence": [
                    {"statement": s, "basis": b, "measurement_ids": [r.measurement_id for r in rs]}
                    for s, b, rs in evidence
                ],
                "alternative_explanations": alternatives,
                "remaining_uncertainties": uncertainties,
            }),
            ("recommend_repair", {"actions": repairs, "verification_steps": verification}),
            ("complete_session", {"outcome": session_outcome, "summary": summary}),
        ]

    def finalize_inconclusive(self, reason: str) -> list[tuple[str, dict[str, Any]]]:
        return [
            ("submit_diagnosis", {
                "outcome": "inconclusive", "summary": reason, "confidence": "low",
                "supporting_evidence": [{"statement": reason, "basis": "observed"}],
                "remaining_uncertainties": ["The deterministic procedure could not continue."],
            }),
            ("complete_session", {"outcome": "inconclusive", "summary": reason}),
        ]

    # ------------------------------------------------------------------ procedure
    def decide(self) -> list[tuple[str, dict[str, Any]]]:
        board = (self.context.get("board_documentation") or {}).get("board_id")
        if board != "FWC-RB4":
            if not any(name == "request_board_information" for name, _ in self.answers):
                return [("request_board_information", {
                    "question": "Please describe the board: main ICs, supply voltage and which "
                    "function fails.",
                })]
            return self.finalize_inconclusive(
                "The deterministic mock provider only has a procedure for the FWC-RB4 board; "
                "no diagnosis can be made for this device."
            )
        symptoms = str((self.context.get("session") or {}).get("reported_symptoms", "")).lower()
        match = re.search(r"\bk([1-4])\b", symptoms) or re.search(r"channel ([1-4])", symptoms)
        ch = int(match.group(1)) if match else 1
        stuck = "stays energ" in symptoms or "remains energ" in symptoms
        try:
            self._common_supply_checks()
            if stuck:
                self._stuck_on(ch)
            else:
                self._no_click(ch)
        except _Issue as issue:
            return issue.calls
        return self.finalize_inconclusive("The procedure ended without a conclusion.")

    def _common_supply_checks(self) -> None:
        v_in = self.measure(_VOLT, "J1.1", "TP1", "Check the 12 V input at the power connector.")
        if v_in.value is None or v_in.value < 10.8:
            raise _Issue(self.finalize(
                outcome="fault_suspected",
                summary=f"The 12 V supply is missing or low at J1 ({v_in.value} V).",
                root_cause="Supply voltage at the J1 input is outside the expected 12 V.",
                confidence="medium", components=[],
                evidence=[("J1 pin 1 to TP1 is below 10.8 V.", "observed", [v_in])],
                alternatives=["Bench supply current limit or wiring fault."],
                uncertainties=["The external supply itself was not measured."],
                repairs=[{"action": "Check the external 12 V supply and its wiring to J1.",
                          "priority": "required"}],
                verification=["Measure J1 pin 1 to TP1: expect 11.4-12.6 V."],
                hypothesis=("External supply fault", "No 12 V at the input connector."),
            ))
        v12 = self.measure(_VOLT, "TP2", "TP1", "Check the +12 V rail after fuse F1.")
        if v12.value is None or v12.value < 10.8:
            r_f1 = self.measure(_OHM, "F1.1", "F1.2", "Check fuse F1 continuity.")
            r_rail = self.measure(_OHM, "TP2", "TP1", "Check the +12 V rail for a short circuit.")
            rail_short = r_rail.value is not None and r_rail.value < 10
            if r_f1.overload:
                raise _Issue(self.finalize(
                    outcome="fault_confirmed",
                    summary="Fuse F1 is open: 12 V is present at J1 but absent on the rail; F1 "
                    "measures open circuit.",
                    root_cause="F1 (1 A fuse) is open.",
                    confidence="high",
                    components=[{"designator": "F1", "failure_mode": "open fuse", "status": "confirmed"}],
                    evidence=[
                        ("12 V present at J1 pin 1.", "observed", [v_in]),
                        ("+12 V rail (TP2) reads about 0 V.", "observed", [v12]),
                        ("F1 reads OL in resistance mode.", "observed", [r_f1]),
                        (("The +12 V rail is shorted to ground." if rail_short else
                          "No short on the +12 V rail; the rail resistance is normal."),
                         "observed", [r_rail]),
                    ],
                    alternatives=["A transient overload may have blown the fuse."],
                    uncertainties=["The event that blew the fuse is unknown." +
                                   (" A rail short is present and must be found first." if rail_short else "")],
                    repairs=[
                        {"action": "Find and clear the +12 V rail short before replacing F1.",
                         "priority": "required"} if rail_short else
                        {"action": "Replace F1 with a 1 A fast-acting 5x20 mm fuse.", "component": "F1",
                         "priority": "required"},
                    ],
                    verification=["Measure TP2 to TP1 with power applied: expect about 12 V.",
                                  "Command channel 1 ON and confirm K1 operates."],
                    hypothesis=("F1 open", "Rail voltage absent with input present; fuse open."),
                ))
            raise _Issue(self.finalize_inconclusive(
                "The +12 V rail is low but F1 is intact; the cause was not identified."))
        v5 = self.measure(_VOLT, "TP3", "TP1", "Check the +5 V logic rail from U2.")
        if v5.value is None or v5.value < 4.75:
            r5 = self.measure(_OHM, "TP3", "TP1", "Check whether the +5 V rail is shorted.")
            if r5.value is not None and r5.value < 10:
                raise _Issue(self.finalize(
                    outcome="fault_suspected",
                    summary="The +5 V rail is low and shorted to ground; a load on the rail is suspected.",
                    root_cause="Short circuit on the +5 V rail.",
                    confidence="medium", components=[],
                    evidence=[("+5 V rail low.", "observed", [v5]),
                              ("+5 V rail resistance to ground is near zero.", "observed", [r5])],
                    alternatives=["U2 output stage shorted."],
                    uncertainties=["The shorted part has not been isolated."],
                    repairs=[{"action": "Isolate loads on the +5 V rail to find the short.",
                              "priority": "required"}],
                    verification=["TP3 to TP1 reads 4.75-5.25 V when powered."],
                    hypothesis=("+5 V rail short", "Low rail voltage with a near-zero rail resistance."),
                ))
            raise _Issue(self.finalize(
                outcome="fault_suspected",
                summary=f"U2 (LM7805) output is {v5.value} V with a good 12 V input and no short "
                "on the 5 V rail, so the regulator is suspected faulty.",
                root_cause="U2 does not regulate: output far below 5 V with adequate input.",
                confidence="medium",
                components=[{"designator": "U2", "failure_mode": "output collapsed", "status": "suspected"}],
                evidence=[
                    ("+12 V input to U2 is normal.", "observed", [v12]),
                    ("+5 V rail is far below the regulator's output range.", "observed", [v5]),
                    ("+5 V rail resistance to ground is not a short.", "observed", [r5]),
                ],
                alternatives=["An intermittent overload that only appears when powered."],
                uncertainties=["U2 was not removed and tested out of circuit."],
                repairs=[{"action": "Replace U2 with an LM7805 (TO-220).", "component": "U2",
                          "priority": "required"}],
                verification=["TP3 to TP1 reads 4.75-5.25 V when powered.",
                              "Command channel 1 ON and confirm K1 operates."],
                hypothesis=("U2 regulator failure", "Low output, good input, no load short."),
            ))

    def _no_click(self, ch: int) -> None:
        v_ctrl = self.measure(_VOLT, f"J2.{ch}", "TP1",
                              f"Check that the controller drives CTRL{ch} high at J2.", label=f"CTRL{ch}")
        if v_ctrl.value is None or v_ctrl.value < 1.5:
            raise _Issue(self.finalize(
                outcome="no_fault_found",
                summary=f"No control signal reaches J2 pin {ch} (CTRL{ch} about 0 V) although the "
                "channel is reported as commanded ON. The board's supplies are normal; the fault "
                "is upstream of the board.",
                root_cause=None, confidence="medium", components=[],
                evidence=[(f"CTRL{ch} at J2 pin {ch} is low.", "observed", [v_ctrl])],
                alternatives=["Controller output fault.", "Broken wire or connector in the harness.",
                              "Controller firmware not commanding the channel."],
                uncertainties=["The controller and harness were not measured; the fault cannot be "
                               "assigned to one of them with the available evidence."],
                repairs=[{"action": f"Measure the controller output for channel {ch} at its own "
                          "connector and check harness continuity to J2.", "priority": "required"}],
                verification=[f"With channel {ch} commanded ON, J2 pin {ch} reads above 3.5 V and "
                              f"K{ch} operates."],
                hypothesis=("Missing control input", "No drive voltage at the board input."),
            ))
        v_en = self.measure(_VOLT, f"U3.{_GATE_EN[ch]}", "TP1", "Check the EN input of the AND gate.",
                            label="EN")
        if v_en.value is None or v_en.value < 3.15:
            raise _Issue(self.finalize_inconclusive("EN is low; check R5 and J2 pin 5."))
        v_drv = self.measure(_VOLT, f"U3.{_GATE_OUT[ch]}", "TP1",
                             f"Check the 74HC08 output DRV{ch} with both inputs high.", label=f"DRV{ch}")
        if v_drv.value is None or v_drv.value < 1.5:
            r_drv = self.measure(_OHM, f"U3.{_GATE_OUT[ch]}", "TP1",
                                 f"Check DRV{ch} for a short to ground.", label=f"DRV{ch}")
            if r_drv.overload or (r_drv.value or 0) > 1000:
                raise _Issue(self.finalize(
                    outcome="fault_suspected",
                    summary=f"U3 gate {ch} output stays low although both inputs are high and its "
                    "output net is not shorted; the 74HC08 gate is suspected faulty.",
                    root_cause=f"U3 (74HC08) gate {ch} output stuck low.",
                    confidence="medium",
                    components=[{"designator": "U3", "failure_mode": f"gate {ch} output stuck low",
                                 "status": "suspected"}],
                    evidence=[
                        (f"CTRL{ch} input is high.", "observed", [v_ctrl]),
                        ("EN input is high.", "observed", [v_en]),
                        (f"DRV{ch} output is low.", "observed", [v_drv]),
                        (f"DRV{ch} is not shorted to ground.", "observed", [r_drv]),
                    ],
                    alternatives=[f"U1 input {ch} loading the net only when powered."],
                    uncertainties=["U3 was not tested out of circuit."],
                    repairs=[{"action": "Replace U3 with a 74HC08.", "component": "U3",
                              "priority": "required"}],
                    verification=[f"With channel {ch} commanded ON, U3 pin {_GATE_OUT[ch]} reads "
                                  f"above 4.4 V and K{ch} operates."],
                    hypothesis=("U3 gate failure", "Correct inputs, wrong output, no short."),
                ))
            raise _Issue(self.finalize_inconclusive(f"DRV{ch} is low and shorted; isolation needed."))
        v_out = self.measure(_VOLT, f"U1.{_ULN_OUT[ch]}", "TP1",
                             f"Check whether U1 sinks the K{ch} coil current.", label=f"OUT{ch}")
        if v_out.value is not None and v_out.value > 10:
            raise _Issue(self.finalize(
                outcome="fault_suspected",
                summary=f"U1 input {ch} is driven high but output {ch} stays at the 12 V rail, so the "
                f"ULN2003A channel {ch} does not conduct.",
                root_cause=f"U1 (ULN2003A) channel {ch} output open.",
                confidence="medium",
                components=[{"designator": "U1", "failure_mode": f"channel {ch} output open",
                             "status": "suspected"}],
                evidence=[
                    (f"DRV{ch} (U1 input) is high.", "observed", [v_drv]),
                    (f"OUT{ch} sits at the rail voltage, so the coil is intact but no current flows.",
                     "interpretation", [v_out]),
                ],
                alternatives=["Open solder joint or trace at U1 pin 8 (GND) or the output pin."],
                uncertainties=["Other channels work, which makes a common ground fault unlikely but "
                               "an open joint on this pin was not excluded."],
                repairs=[{"action": f"Inspect and reflow U1 pins {ch} and {_ULN_OUT[ch]}; if the "
                          "fault persists replace U1 (ULN2003A).", "component": "U1",
                          "priority": "required"}],
                verification=[f"With channel {ch} commanded ON, U1 pin {_ULN_OUT[ch]} reads below "
                              f"1.1 V and K{ch} operates."],
                hypothesis=("U1 channel failure", "Input high, output not pulled low."),
            ))
        v_coil = self.measure(_VOLT, f"K{ch}.A1", f"K{ch}.A2", f"Measure the voltage across the K{ch} coil.")
        r_coil = self.measure(_OHM, f"K{ch}.A1", f"K{ch}.A2", f"Measure the K{ch} coil resistance.")
        if r_coil.overload:
            raise _Issue(self.finalize(
                outcome="fault_confirmed",
                summary=f"K{ch} has full voltage across its coil but does not operate, and its coil "
                "measures open circuit.",
                root_cause=f"K{ch} relay coil open.",
                confidence="high",
                components=[{"designator": f"K{ch}", "failure_mode": "open coil", "status": "confirmed"}],
                evidence=[
                    (f"U1 output {ch} is pulled low (channel conducting).", "observed", [v_out]),
                    (f"About 12 V across the K{ch} coil.", "observed", [v_coil]),
                    (f"K{ch} coil reads OL.", "observed", [r_coil]),
                ],
                alternatives=[],
                uncertainties=["Coil resistance was measured in circuit; an OL reading cannot be "
                               "explained by parallel paths."],
                repairs=[{"action": f"Replace relay K{ch} (12 V coil, SRD-12VDC-SL-C or equivalent).",
                          "component": f"K{ch}", "priority": "required"}],
                verification=[f"K{ch} coil reads about 400 Ohm.",
                              f"With channel {ch} commanded ON, K{ch} clicks and COM-NO closes."],
                hypothesis=(f"K{ch} coil open", "Voltage across coil, no pickup, OL coil."),
            ))
        raise _Issue(self.finalize(
            outcome="no_fault_found",
            summary=f"The board drives K{ch} correctly: supplies are normal, the control chain is "
            f"correct and the coil is energised with a normal coil resistance. The reported fault "
            "is likely outside the tested circuit.",
            root_cause=None, confidence="medium", components=[],
            evidence=[
                (f"CTRL{ch} control input is high.", "observed", [v_ctrl]),
                (f"DRV{ch} drive to U1 is high.", "observed", [v_drv]),
                (f"U1 output {ch} is pulled low.", "observed", [v_out]),
                (f"About 12 V across the K{ch} coil.", "observed", [v_coil]),
                (f"K{ch} coil resistance is normal.", "observed", [r_coil]),
            ],
            alternatives=[f"Worn or contaminated K{ch} contacts.", "Load wiring or the load itself.",
                          "Intermittent fault not present during the test."],
            uncertainties=[f"K{ch} contact resistance under load was not measured.",
                           "The load circuit was not tested."],
            repairs=[{"action": f"Check K{ch} contact continuity (COM-NO energised) and the load "
                      "wiring.", "priority": "recommended"}],
            verification=[f"Confirm the load operates when channel {ch} is commanded ON."],
            hypothesis=("Fault outside the board", "Board-level chain verified."),
        ))

    def _stuck_on(self, ch: int) -> None:
        out_pin = _ULN_OUT[ch]
        v_drv = self.measure(_VOLT, f"U1.{ch}", "TP1", f"Check the U1 input {ch} while commanded OFF.",
                             label=f"DRV{ch}")
        v_out = self.measure(_VOLT, f"U1.{out_pin}", "TP1", f"Check OUT{ch} while commanded OFF.",
                             label=f"OUT{ch}")
        if v_drv.value is not None and v_drv.value > 1.8:
            raise _Issue(self.finalize_inconclusive(f"U1 input {ch} is high although the channel is "
                                                    "commanded OFF; check the control chain."))
        if v_out.value is None or v_out.value > 1.0:
            raise _Issue(self.finalize_inconclusive("OUT is not held low; the cause was not found."))
        r_out = self.measure(_OHM, f"U1.{out_pin}", "TP1", f"Check OUT{ch} for a short to ground.")
        if r_out.value is None or r_out.value >= 10:
            raise _Issue(self.finalize_inconclusive("OUT is low when powered but not shorted."))
        self.act("isolate_pin", f"U1.{out_pin}",
                 f"Desolder and lift U1 pin {out_pin} so it no longer touches its pad.",
                 "Separate the U1 output from the rest of the net to locate the short.")
        r_net = self.measure(_OHM, f"K{ch}.A2", "TP1", f"Re-check the OUT{ch} net with U1 pin lifted.",
                             at_phase=1)
        if r_net.value is None or r_net.value > 1000:
            raise _Issue(self.finalize(
                outcome="fault_confirmed",
                summary=f"OUT{ch} is shorted to ground inside U1: the short disappears when U1 pin "
                f"{out_pin} is lifted.",
                root_cause=f"U1 (ULN2003A) channel {ch} output shorted.",
                confidence="high",
                components=[{"designator": "U1", "failure_mode": f"channel {ch} output shorted",
                             "status": "confirmed"}],
                evidence=[(f"OUT{ch} low while commanded OFF.", "observed", [v_out]),
                          (f"OUT{ch} near 0 Ohm to ground in circuit.", "observed", [r_out]),
                          ("Short absent with the U1 pin lifted.", "observed", [r_net])],
                alternatives=[], uncertainties=[],
                repairs=[{"action": "Replace U1 (ULN2003A).", "component": "U1", "priority": "required"}],
                verification=[f"K{ch} releases when channel {ch} is commanded OFF."],
                hypothesis=("U1 output short", "Short follows the IC pin."),
            ))
        cap = f"C{ch + 6}"
        self.act("isolate_pin", f"{cap}.1",
                 f"Desolder and lift one end ({cap} pin 1) of capacitor {cap}.",
                 f"{cap} is the other part connecting OUT{ch} to ground.")
        r_net2 = self.measure(_OHM, f"K{ch}.A2", "TP1", f"Re-check the OUT{ch} net with {cap} lifted.",
                              at_phase=2)
        if r_net2.value is not None and r_net2.value > 1000:
            raise _Issue(self.finalize(
                outcome="fault_confirmed",
                summary=f"Capacitor {cap} is shorted and holds OUT{ch} at ground, keeping K{ch} "
                f"energised. Isolation proved the short is not in U1.",
                root_cause=f"{cap} (100 nF, OUT{ch} to GND) shorted.",
                confidence="high",
                components=[{"designator": cap, "failure_mode": "short circuit", "status": "confirmed"}],
                evidence=[
                    (f"U1 input {ch} low (channel commanded OFF).", "observed", [v_drv]),
                    (f"OUT{ch} near 0 V while commanded OFF.", "observed", [v_out]),
                    (f"OUT{ch} near 0 Ohm to ground in circuit.", "observed", [r_out]),
                    (f"Short remains with U1 pin {out_pin} lifted.", "observed", [r_net]),
                    (f"Short disappears with {cap} lifted.", "observed", [r_net2]),
                ],
                alternatives=[],
                uncertainties=[f"U1 pin {out_pin} must be re-soldered; its joint should be inspected."],
                repairs=[
                    {"action": f"Replace {cap} with a 100 nF 50 V ceramic capacitor.", "component": cap,
                     "priority": "required"},
                    {"action": f"Re-solder U1 pin {out_pin}.", "component": "U1", "priority": "required"},
                ],
                verification=[f"OUT{ch} to TP1 reads several kOhm de-energised.",
                              f"K{ch} releases when channel {ch} is commanded OFF."],
                hypothesis=(f"{cap} shorted", "Short follows the capacitor during isolation."),
            ))
        raise _Issue(self.finalize_inconclusive(
            f"The OUT{ch} short remains after isolating U1 and {cap}; inspect the PCB for bridges."))


def _ref(probe: Any) -> str:
    if not isinstance(probe, dict):
        return ""
    designator = str(probe.get("designator", "")).upper()
    pin = probe.get("pin")
    return f"{designator}.{pin}" if pin else designator


class MockDiagnosticProvider(AIProvider):
    kind = "mock"

    def capabilities(self) -> frozenset[ProviderCapability]:
        return frozenset({ProviderCapability.TOOL_CALLING, ProviderCapability.TEXT_GENERATION})

    async def generate(self, request: GenerationRequest) -> GenerationResponse:
        proc = _Procedure(request)
        if proc.continue_requested:
            return GenerationResponse(
                text="The deterministic mock procedure has no further tests to propose.",
                tool_calls=[], usage=Usage(0, 0, 0), finish_reason="STOP",
                model_version=MOCK_MODEL_ID,
            )
        available = {t.name for t in request.tools}
        planned = [(n, a) for n, a in proc.decide() if n in available]
        calls = [
            ToolCall(call_id=f"mock_{proc.turn}_{i}", name=name, arguments=args)
            for i, (name, args) in enumerate(planned)
        ]
        return GenerationResponse(
            text=None, tool_calls=calls, usage=Usage(0, 0, 0), finish_reason="STOP",
            model_version=MOCK_MODEL_ID,
        )

    async def test_connection(self, model: str, *, generate: bool = False) -> ConnectionTestResult:
        return ConnectionTestResult(
            ok=True, message="Deterministic mock provider is available (no network, no AI).",
            model_found=model == MOCK_MODEL_ID,
        )

    async def list_models(self) -> list[ModelInfo]:
        return [ModelInfo(MOCK_MODEL_ID, "Deterministic mock diagnostician",
                          "Fixed FWC-RB4 test procedure for automated testing. Not an AI model.")]
