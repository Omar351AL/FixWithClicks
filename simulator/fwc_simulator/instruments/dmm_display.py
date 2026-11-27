"""Display formatting and range selection for the simulated 6000-count multimeter.

These ranges and accuracy figures describe the *simulated* instrument only. They are
not the specification of any commercial multimeter.
"""

from __future__ import annotations

from dataclasses import dataclass

OVERLOAD = "OL"


@dataclass(frozen=True, slots=True)
class RangeResult:
    value: float | None
    display: str
    range_label: str
    overload: bool


_VOLT_RANGES = (
    (0.6, 0.0001, "600 mV", lambda v: f"{v * 1000:.1f} mV"),
    (6.0, 0.001, "6 V", lambda v: f"{v:.3f} V"),
    (60.0, 0.01, "60 V", lambda v: f"{v:.2f} V"),
    (600.0, 0.1, "600 V", lambda v: f"{v:.1f} V"),
)

_OHM_RANGES = (
    (600.0, 0.1, "600 Ohm", lambda r: f"{r:.1f} Ohm"),
    (6_000.0, 1.0, "6 kOhm", lambda r: f"{r / 1e3:.3f} kOhm"),
    (60_000.0, 10.0, "60 kOhm", lambda r: f"{r / 1e3:.2f} kOhm"),
    (600_000.0, 100.0, "600 kOhm", lambda r: f"{r / 1e3:.1f} kOhm"),
    (6_000_000.0, 1_000.0, "6 MOhm", lambda r: f"{r / 1e6:.3f} MOhm"),
    (60_000_000.0, 10_000.0, "60 MOhm", lambda r: f"{r / 1e6:.2f} MOhm"),
)


def _quantise(value: float, resolution: float) -> float:
    return round(round(value / resolution) * resolution, 6)


def format_voltage(volts: float) -> RangeResult:
    for limit, resolution, label, fmt in _VOLT_RANGES:
        if abs(volts) < limit:
            q = _quantise(volts, resolution)
            return RangeResult(q, fmt(q), label, False)
    return RangeResult(None, OVERLOAD, "600 V", True)


def format_resistance(ohms: float | None) -> RangeResult:
    if ohms is None:
        return RangeResult(None, OVERLOAD, "60 MOhm", True)
    for limit, resolution, label, fmt in _OHM_RANGES:
        if ohms < limit:
            q = _quantise(ohms, resolution)
            return RangeResult(q, fmt(q), label, False)
    return RangeResult(None, OVERLOAD, "60 MOhm", True)


def format_continuity(ohms: float | None) -> RangeResult:
    if ohms is None or ohms >= 600.0:
        return RangeResult(None, OVERLOAD, "600 Ohm", True)
    q = _quantise(ohms, 0.1)
    return RangeResult(q, f"{q:.1f} Ohm", "600 Ohm", False)


def format_diode(volts: float | None) -> RangeResult:
    if volts is None:
        return RangeResult(None, OVERLOAD, "diode 3 V", True)
    q = _quantise(volts, 0.001)
    return RangeResult(q, f"{q:.3f} V", "diode 3 V", False)
