"""Diagnostic workflow tools: observations, hypotheses, diagnosis, repair, verification, completion."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select, update

from app.ai.tools.arguments import (
    CompleteSessionArgs,
    DiagnosisArgs,
    HypothesisArgs,
    ObservationArgs,
    RepairArgs,
    VerificationArgs,
)
from app.ai.tools.framework import (
    Completed,
    NeedsTechnician,
    Rejected,
    ToolContext,
    ToolHandler,
    ToolOutcome,
)
from app.diagnostics.models import (
    Diagnosis,
    Hypothesis,
    Observation,
    RepairRecommendation,
    TechnicianRequest,
)
from app.measurements.models import Measurement
from app.sessions.models import ToolInvocation
from app.sessions.state_machine import SessionStage


async def _unknown_measurement_ids(ctx: ToolContext, ids: list[str]) -> list[str]:
    if not ids:
        return []
    parsed: dict[str, uuid.UUID] = {}
    bad: list[str] = []
    for raw in ids:
        try:
            parsed[raw] = uuid.UUID(raw)
        except ValueError:
            bad.append(raw)
    if parsed:
        found = set(
            await ctx.db.scalars(
                select(Measurement.id).where(
                    Measurement.session_id == ctx.session.id,
                    Measurement.id.in_(list(parsed.values())),
                )
            )
        )
        bad.extend(raw for raw, uid in parsed.items() if uid not in found)
    return bad


def _reject_ids(bad: list[str]) -> Rejected:
    return Rejected(
        "Unknown measurement_ids for this session: " + ", ".join(bad[:5])
        + ". Use ids returned by measurement tools or get_measurement_history.",
        None,
    )


class ObservationHandler(ToolHandler):
    async def start(self, ctx: ToolContext, inv: ToolInvocation, args: ObservationArgs) -> ToolOutcome:
        if bad := await _unknown_measurement_ids(ctx, args.measurement_ids):
            return _reject_ids(bad)
        obs = Observation(
            session_id=ctx.session.id,
            statement=args.statement,
            basis=args.basis.value,
            source="model",
            measurement_ids=args.measurement_ids,
        )
        ctx.db.add(obs)
        await ctx.db.flush()
        ctx.timeline.record(
            ctx.session, "observation.recorded", args.statement, actor="model",
            payload={"observation_id": str(obs.id), "basis": args.basis.value},
        )
        return Completed({"status": "recorded", "observation_id": str(obs.id)})


class HypothesisHandler(ToolHandler):
    async def start(self, ctx: ToolContext, inv: ToolInvocation, args: HypothesisArgs) -> ToolOutcome:
        if bad := await _unknown_measurement_ids(ctx, args.evidence_measurement_ids):
            return _reject_ids(bad)
        existing = await ctx.db.scalar(
            select(Hypothesis).where(
                Hypothesis.session_id == ctx.session.id, Hypothesis.key == args.key
            )
        )
        if existing is None:
            existing = Hypothesis(session_id=ctx.session.id, key=args.key)
            ctx.db.add(existing)
        existing.title = args.title
        existing.description = args.description
        existing.status = args.status.value
        existing.likelihood = args.likelihood.value
        existing.rationale = args.rationale
        existing.evidence_measurement_ids = args.evidence_measurement_ids
        await ctx.db.flush()
        ctx.timeline.record(
            ctx.session, "hypothesis.updated",
            f"{args.key} {args.title}: {args.status.value} ({args.likelihood.value})",
            actor="model",
            payload={"key": args.key, "status": args.status.value},
        )
        return Completed({"status": "saved", "key": args.key})


class DiagnosisHandler(ToolHandler):
    async def start(self, ctx: ToolContext, inv: ToolInvocation, args: DiagnosisArgs) -> ToolOutcome:
        ids = [i for e in args.supporting_evidence for i in e.measurement_ids]
        if bad := await _unknown_measurement_ids(ctx, ids):
            return _reject_ids(bad)
        await ctx.db.execute(
            update(Diagnosis)
            .where(Diagnosis.session_id == ctx.session.id, Diagnosis.superseded.is_(False))
            .values(superseded=True)
        )
        diag = Diagnosis(
            session_id=ctx.session.id,
            outcome=args.outcome.value,
            summary=args.summary,
            root_cause=args.root_cause,
            confidence=args.confidence.value,
            faulty_components=[c.model_dump(mode="json") for c in args.faulty_components],
            supporting_evidence=[e.model_dump(mode="json") for e in args.supporting_evidence],
            alternative_explanations=args.alternative_explanations,
            remaining_uncertainties=args.remaining_uncertainties,
        )
        ctx.db.add(diag)
        await ctx.db.flush()
        ctx.session.stage = SessionStage.CONCLUSION
        ctx.session.outcome = args.outcome.value
        ctx.timeline.record(
            ctx.session, "diagnosis.submitted",
            f"Model diagnosis ({args.outcome.value}, confidence {args.confidence.value}): "
            f"{args.summary}",
            actor="model",
            payload={"diagnosis_id": str(diag.id), "outcome": args.outcome.value},
        )
        return Completed({"status": "recorded", "diagnosis_id": str(diag.id)})


class RepairHandler(ToolHandler):
    async def start(self, ctx: ToolContext, inv: ToolInvocation, args: RepairArgs) -> ToolOutcome:
        rec = RepairRecommendation(
            session_id=ctx.session.id,
            actions=[a.model_dump(mode="json") for a in args.actions],
            verification_steps=args.verification_steps,
            safety_notes=args.safety_notes,
        )
        ctx.db.add(rec)
        await ctx.db.flush()
        ctx.timeline.record(
            ctx.session, "repair.recommended",
            "Repair recommended: " + "; ".join(a.action for a in args.actions),
            actor="model",
            payload={"repair_id": str(rec.id)},
        )
        return Completed({"status": "recorded", "repair_id": str(rec.id)})


class VerificationHandler(ToolHandler):
    async def start(self, ctx: ToolContext, inv: ToolInvocation, args: VerificationArgs) -> ToolOutcome:
        ctx.session.stage = SessionStage.VERIFICATION
        return NeedsTechnician(
            "verification", "Post-repair verification", args.instruction, {"checks": args.checks}
        )

    async def resume(
        self, ctx: ToolContext, inv: ToolInvocation, args: VerificationArgs, request: TechnicianRequest
    ) -> ToolOutcome:
        r: dict[str, Any] = request.response or {}
        if request.status == "declined":
            return Completed({"status": "not_performed", "note": r.get("note")})
        ctx.timeline.record(
            ctx.session, "verification.reported",
            f"Verification reported by technician: {r.get('result')}",
            actor="technician", payload={"result": r.get("result")},
        )
        return Completed({"status": "reported", "result": r.get("result"), "note": r.get("note")})


class CompleteSessionHandler(ToolHandler):
    """Ask the technician to review the conclusion. Accepting finalises the session."""

    async def start(self, ctx: ToolContext, inv: ToolInvocation, args: CompleteSessionArgs) -> ToolOutcome:
        diag = await ctx.db.scalar(
            select(Diagnosis).where(
                Diagnosis.session_id == ctx.session.id, Diagnosis.superseded.is_(False)
            )
        )
        if diag is None:
            return Rejected(
                "Submit a diagnosis with submit_diagnosis before completing the session.",
                "diagnosis_before_completion",
            )
        return NeedsTechnician(
            "review_conclusion",
            "Review the diagnostic conclusion",
            args.summary,
            {"proposed_outcome": args.outcome.value, "diagnosis_id": str(diag.id)},
            "REVIEWING_RESULTS",
        )

    async def resume(
        self, ctx: ToolContext, inv: ToolInvocation, args: CompleteSessionArgs, request: TechnicianRequest
    ) -> ToolOutcome:
        r = request.response or {}
        if r.get("action") == "accept":
            return Completed({"status": "accepted"}, terminal=True)
        return Completed(
            {
                "status": "continue_investigation",
                "technician_note": r.get("note") or "The technician asked to continue.",
            }
        )
