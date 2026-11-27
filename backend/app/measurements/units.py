"""Unit normalisation for manually entered readings.

The original reading (value + unit as entered) is preserved in ``display_value``; the
normalised SI value is stored in ``value``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from fwc_instruments import MeasurementFunction

_SCALES: dict[MeasurementFunction, dict[str, float]] = {
    MeasurementFunction.DC_VOLTAGE: {"V": 1.0, "mV": 1e-3},
    MeasurementFunction.DIODE: {"V": 1.0, "mV": 1e-3},
    MeasurementFunction.RESISTANCE: {"ohm": 1.0, "kohm": 1e3, "Mohm": 1e6},
    MeasurementFunction.CONTINUITY: {"ohm": 1.0, "kohm": 1e3},
}

_SI_UNIT = {
    MeasurementFunction.DC_VOLTAGE: "V",
    MeasurementFunction.DIODE: "V",
    MeasurementFunction.RESISTANCE: "ohm",
    MeasurementFunction.CONTINUITY: "ohm",
}

_UNIT_LABEL = {"V": "V", "mV": "mV", "ohm": "Ohm", "kohm": "kOhm", "Mohm": "MOhm"}


class UnitError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class NormalisedReading:
    value: float | None
    unit: str
    display: str
    overload: bool
    continuity: bool | None


def accepted_units(function: MeasurementFunction) -> list[str]:
    return list(_SCALES.get(function, {}))


def normalise_manual_reading(
    function: MeasurementFunction,
    *,
    value: float | None,
    unit: str | None,
    overload: bool,
    continuity: bool | None = None,
) -> NormalisedReading:
    if function not in _SCALES:
        raise UnitError(f"Manual entry is not supported for {function.value}")
    si_unit = _SI_UNIT[function]
    if overload:
        return NormalisedReading(None, si_unit, "OL", True,
                                 False if function is MeasurementFunction.CONTINUITY else None)
    if value is None or unit is None:
        raise UnitError("A value and unit are required unless the meter shows OL (overload)")
    if not math.isfinite(value):
        raise UnitError("Value must be a finite number")
    scales = _SCALES[function]
    if unit not in scales:
        raise UnitError(f"Unit {unit!r} is not valid here; use one of {', '.join(scales)}")
    if function in (MeasurementFunction.RESISTANCE, MeasurementFunction.CONTINUITY) and value < 0:
        raise UnitError("Resistance cannot be negative")
    display = f"{value:g} {_UNIT_LABEL[unit]}"
    return NormalisedReading(value * scales[unit], si_unit, display, False, continuity)
