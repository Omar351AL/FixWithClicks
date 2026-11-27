"""Persisting and serialising measurements."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.measurements.models import Measurement
from app.sessions.models import DiagnosticSession
from fwc_instruments import ProbePoint, Reading


def probe_to_dict(probe: ProbePoint) -> dict[str, Any]:
    return {
        "designator": probe.designator.upper(),
        "pin": probe.pin,
        "label": probe.label,
        "ref": probe.ref,
        "description": probe.describe(),
    }


def record_measurement(
    db: AsyncSession,
    session: DiagnosticSession,
    *,
    reading: Reading,
    positive: ProbePoint,
    negative: ProbePoint,
    instrument_id: str,
    tool_invocation_id: uuid.UUID | None,
    purpose: str | None,
) -> Measurement:
    session.measurement_sequence += 1
    uncertainty = None
    if reading.uncertainty is not None:
        u = reading.uncertainty
        uncertainty = {
            "percent_of_reading": u.percent_of_reading,
            "digits": u.digits,
            "absolute": u.absolute,
            "source": u.source,
        }
    measurement = Measurement(
        session_id=session.id,
        sequence=session.measurement_sequence,
        tool_invocation_id=tool_invocation_id,
        instrument_id=instrument_id,
        source_type=reading.source_type.value,
        measurement_type=reading.function.value,
        mode=reading.function.value,
        value=reading.value,
        unit=reading.unit,
        display_value=reading.display,
        overload=reading.overload,
        continuity=reading.continuity,
        instrument_range=reading.range_label,
        positive_probe=probe_to_dict(positive),
        negative_probe=probe_to_dict(negative),
        reference_node=negative.ref,
        component=positive.designator.upper(),
        pin=positive.pin,
        purpose=purpose,
        uncertainty=uncertainty,
        quality=reading.quality,
        raw_response=reading.raw,
        power_state=session.power_state,
        board_state_revision=session.board_state_revision,
        measured_at=reading.acquired_at,
    )
    db.add(measurement)
    return measurement


def measurement_for_model(m: Measurement) -> dict[str, Any]:
    """Compact, validated summary sent to the model (no raw instrument payload)."""
    return {
        "measurement_id": str(m.id),
        "sequence": m.sequence,
        "function": m.measurement_type,
        "positive_probe": m.positive_probe.get("ref"),
        "negative_probe": m.negative_probe.get("ref"),
        "display": m.display_value,
        "value": m.value,
        "unit": m.unit,
        "overload": m.overload,
        "continuity": m.continuity,
        "instrument_range": m.instrument_range,
        "source_type": m.source_type,
        "power_state": m.power_state,
    }


def serialize_measurement(m: Measurement) -> dict[str, Any]:
    return {
        "id": str(m.id),
        "session_id": str(m.session_id),
        "sequence": m.sequence,
        "tool_invocation_id": str(m.tool_invocation_id) if m.tool_invocation_id else None,
        "instrument_id": m.instrument_id,
        "source_type": m.source_type,
        "measurement_type": m.measurement_type,
        "value": m.value,
        "unit": m.unit,
        "display_value": m.display_value,
        "overload": m.overload,
        "continuity": m.continuity,
        "instrument_range": m.instrument_range,
        "positive_probe": m.positive_probe,
        "negative_probe": m.negative_probe,
        "reference_node": m.reference_node,
        "component": m.component,
        "pin": m.pin,
        "purpose": m.purpose,
        "uncertainty": m.uncertainty,
        "quality": m.quality,
        "power_state": m.power_state,
        "board_state_revision": m.board_state_revision,
        "measured_at": m.measured_at.isoformat(),
    }


async def list_measurements(db: AsyncSession, session_id: uuid.UUID) -> list[Measurement]:
    rows = await db.scalars(
        select(Measurement).where(Measurement.session_id == session_id).order_by(Measurement.sequence)
    )
    return list(rows)
