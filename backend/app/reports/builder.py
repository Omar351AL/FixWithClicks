"""Structured diagnostic report generation and Markdown rendering.

Reports are assembled deterministically from persisted session data. Model-generated
content (diagnosis, hypotheses, recommendations) is labelled as such, and simulated
measurements are labelled as simulated.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import __version__
from app.authentication.models import User
from app.diagnostics.models import (
    Diagnosis,
    Hypothesis,
    Observation,
    RepairRecommendation,
    TechnicianRequest,
)
from app.instruments.service import FUNCTION_LABELS
from app.measurements.service import list_measurements, serialize_measurement
from app.reports.models import DiagnosticReport
from app.sessions.models import DiagnosticSession, ToolInvocation

FORMAT_VERSION = "1"


async def build_report_content(db: AsyncSession, session: DiagnosticSession) -> dict[str, Any]:
    owner = await db.get(User, session.owner_id)
    measurements = await list_measurements(db, session.id)
    diagnosis = await db.scalar(
        select(Diagnosis)
        .where(Diagnosis.session_id == session.id, Diagnosis.superseded.is_(False))
        .order_by(Diagnosis.created_at.desc())
    )
    hypotheses = list(await db.scalars(
        select(Hypothesis).where(Hypothesis.session_id == session.id).order_by(Hypothesis.key)))
    observations = list(await db.scalars(
        select(Observation).where(Observation.session_id == session.id).order_by(Observation.created_at)))
    repairs = list(await db.scalars(
        select(RepairRecommendation).where(RepairRecommendation.session_id == session.id)
        .order_by(RepairRecommendation.created_at)))
    invocations = list(await db.scalars(
        select(ToolInvocation).where(ToolInvocation.session_id == session.id)
        .order_by(ToolInvocation.model_turn, ToolInvocation.call_index)))
    requests = list(await db.scalars(
        select(TechnicianRequest).where(TechnicianRequest.session_id == session.id)
        .order_by(TechnicianRequest.created_at)))

    sources = sorted({m.source_type for m in measurements})
    procedures = [
        {
            "turn": inv.model_turn,
            "tool": inv.tool_name,
            "status": inv.status,
            "summary": _procedure_summary(inv),
        }
        for inv in invocations
    ]
    verification = [
        {"instruction": r.instruction, "checks": r.details.get("checks", []),
         "status": r.status, "response": r.response}
        for r in requests if r.kind == "verification"
    ]
    actions = [
        {"title": r.title, "status": r.status,
         "note": (r.response or {}).get("note")}
        for r in requests if r.kind == "technician_action"
    ]
    return {
        "format_version": FORMAT_VERSION,
        "generator": f"FixWithClicks backend {__version__}",
        "session": {
            "id": str(session.id),
            "title": session.title,
            "status": session.status,
            "outcome": session.outcome,
            "technician": owner.display_name if owner else None,
            "created_at": session.created_at.isoformat(),
            "started_at": session.started_at.isoformat() if session.started_at else None,
            "completed_at": session.completed_at.isoformat() if session.completed_at else None,
            "model_turns": session.model_turns,
            "tool_calls": session.tool_calls_count,
        },
        "device": {
            "name": session.device_name,
            "board_identifier": session.board_identifier,
            "description": session.device_description,
        },
        "reported_fault": session.reported_symptoms,
        "instruments": {
            "instrument_id": session.instrument_id,
            "mode": session.instrument_mode,
            "measurement_source_types": sources,
            "contains_simulated_data": "simulated" in sources,
        },
        "ai_model": {
            "provider": session.provider,
            "model_identifier": session.model_identifier,
            "display_name": session.model_display_name,
            "prompt_version": session.prompt_version,
            "tokens": {"input": session.input_tokens, "output": session.output_tokens},
        },
        "measurements": [serialize_measurement(m) for m in measurements],
        "procedures": procedures,
        "technician_actions": actions,
        "observations": [
            {"statement": o.statement, "basis": o.basis, "source": o.source,
             "measurement_ids": o.measurement_ids}
            for o in observations
        ],
        "hypotheses": [
            {"key": h.key, "title": h.title, "status": h.status, "likelihood": h.likelihood,
             "rationale": h.rationale}
            for h in hypotheses
        ],
        "diagnosis": None if diagnosis is None else {
            "generated_by": "model",
            "outcome": diagnosis.outcome,
            "summary": diagnosis.summary,
            "root_cause": diagnosis.root_cause,
            "confidence": diagnosis.confidence,
            "faulty_components": diagnosis.faulty_components,
            "evidence": diagnosis.supporting_evidence,
            "alternative_explanations": diagnosis.alternative_explanations,
            "remaining_uncertainties": diagnosis.remaining_uncertainties,
        },
        "repair_recommendations": [
            {"generated_by": "model", "actions": r.actions,
             "verification_steps": r.verification_steps, "safety_notes": r.safety_notes}
            for r in repairs
        ],
        "post_repair_verification": verification,
        "disclaimers": _disclaimers(sources),
    }


def _procedure_summary(inv: ToolInvocation) -> str:
    args = inv.arguments or {}
    if inv.tool_name in ("measure_voltage", "measure_resistance", "test_continuity", "test_diode"):
        pos = args.get("positive_probe") or {}
        neg = args.get("negative_probe") or {}
        ref = lambda p: f"{p.get('designator', '?')}{'.' + str(p['pin']) if p.get('pin') else ''}"  # noqa: E731
        result = inv.result or {}
        return f"{ref(pos)} to {ref(neg)}: {result.get('display') or result.get('status') or inv.status}"
    if inv.tool_name == "request_technician_action":
        return f"{args.get('action_kind')}" + (f" {args.get('target')}" if args.get("target") else "")
    return inv.error or (inv.result or {}).get("status", inv.status)


def _disclaimers(sources: list[str]) -> list[str]:
    out = [
        "The diagnosis, hypotheses and repair recommendations were generated by an AI model "
        "(or by the deterministic test procedure) and must be reviewed by a qualified technician.",
        "In-circuit measurements are influenced by surrounding components.",
    ]
    if "simulated" in sources:
        out.insert(0, "This report contains SIMULATED measurements produced by the FixWithClicks "
                      "simulator. They are not measurements of a physical board.")
    if "manual_entry" in sources:
        out.append("Manually entered readings depend on the technician's instrument and transcription.")
    return out


async def generate_report(
    db: AsyncSession, session: DiagnosticSession, *, generated_by: uuid.UUID | None
) -> DiagnosticReport:
    content = await build_report_content(db, session)
    last = await db.scalar(
        select(func.max(DiagnosticReport.version)).where(DiagnosticReport.session_id == session.id)
    )
    report = DiagnosticReport(
        session_id=session.id, version=(last or 0) + 1, generated_by=generated_by,
        content=content, format_version=FORMAT_VERSION,
    )
    db.add(report)
    await db.flush()
    return report


def _md_list(items: list[str]) -> str:
    return "\n".join(f"- {i}" for i in items) if items else "- None recorded"


def render_markdown(content: dict[str, Any]) -> str:
    s, d, dx = content["session"], content["device"], content.get("diagnosis")
    lines = [
        f"# Diagnostic report: {s['title']}",
        "",
        *(f"> **{x}**" for x in content["disclaimers"][:1]),
        "",
        "## Session",
        f"- Session ID: `{s['id']}`",
        f"- Status: {s['status']} | Outcome: {s.get('outcome') or 'n/a'}",
        f"- Technician: {s.get('technician') or 'n/a'}",
        f"- Started: {s.get('started_at') or 'n/a'} | Completed: {s.get('completed_at') or 'n/a'}",
        f"- AI model: {content['ai_model'].get('display_name')} "
        f"({content['ai_model'].get('provider')} / `{content['ai_model'].get('model_identifier')}`), "
        f"prompt `{content['ai_model'].get('prompt_version')}`",
        f"- Instrument: `{content['instruments']['instrument_id']}` "
        f"(sources: {', '.join(content['instruments']['measurement_source_types']) or 'none'})",
        "",
        "## Device and reported fault",
        f"- Device: {d['name']}" + (f" ({d['board_identifier']})" if d.get("board_identifier") else ""),
        f"- Reported fault: {content['reported_fault']}",
        "",
        "## Diagnosis (model-generated)",
    ]
    if dx:
        lines += [
            f"- Outcome: **{dx['outcome']}** (confidence {dx['confidence']})",
            f"- Summary: {dx['summary']}",
            f"- Root cause: {dx.get('root_cause') or 'not identified'}",
            "- Faulty components:",
            *(f"  - {c['designator']}: {c['failure_mode']} ({c['status']})"
              for c in dx["faulty_components"]
              or [{"designator": "none", "failure_mode": "-", "status": "-"}]),
            "",
            "### Evidence",
            _md_list([f"[{e['basis']}] {e['statement']}" for e in dx["evidence"]]),
            "",
            "### Alternative explanations",
            _md_list(dx["alternative_explanations"]),
            "",
            "### Remaining uncertainties",
            _md_list(dx["remaining_uncertainties"]),
        ]
    else:
        lines.append("No diagnosis was submitted.")
    lines += ["", "## Measurements", "",
              "| # | Function | + probe | - probe | Reading | Source | Power |",
              "|---|---|---|---|---|---|---|"]
    for m in content["measurements"]:
        label = FUNCTION_LABELS.get(m["measurement_type"], m["measurement_type"]) if isinstance(
            m["measurement_type"], str) else m["measurement_type"]
        lines.append(
            f"| {m['sequence']} | {label} | {m['positive_probe'].get('ref')} | "
            f"{m['negative_probe'].get('ref')} | {m['display_value']} | {m['source_type'].upper()} | "
            f"{m['power_state']} |"
        )
    lines += ["", "## Procedures performed", ""]
    lines += [f"{i + 1}. `{p['tool']}` - {p['summary']} ({p['status']})"
              for i, p in enumerate(content["procedures"])] or ["None"]
    lines += ["", "## Repair recommendations (model-generated)", ""]
    for r in content["repair_recommendations"]:
        for a in r["actions"]:
            component = f" ({a['component']})" if a.get("component") else ""
            lines.append(f"- [{a['priority']}] {a['action']}{component}")
        if r["verification_steps"]:
            lines += ["", "Post-repair verification:", _md_list(r["verification_steps"])]
    if not content["repair_recommendations"]:
        lines.append("None recorded.")
    lines += ["", "## Disclaimers", _md_list(content["disclaimers"]), ""]
    return "\n".join(lines)
