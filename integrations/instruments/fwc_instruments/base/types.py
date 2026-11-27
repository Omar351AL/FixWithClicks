"""Value types shared by every instrument driver.

All types are immutable dataclasses with no third-party dependencies. The backend maps
them to its own Pydantic/ORM models at the boundary.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any


class MeasurementFunction(StrEnum):
    """Measurement functions an instrument may support.

    An instrument declares the subset it actually supports through
    :class:`InstrumentCapabilities`; callers must never assume support.
    """

    DC_VOLTAGE = "dc_voltage"
    AC_VOLTAGE = "ac_voltage"
    DC_CURRENT = "dc_current"
    RESISTANCE = "resistance"
    CONTINUITY = "continuity"
    DIODE = "diode"
    CAPACITANCE = "capacitance"
    FREQUENCY = "frequency"
    WAVEFORM = "waveform"


#: Canonical SI unit reported for each function.
FUNCTION_UNITS: dict[MeasurementFunction, str] = {
    MeasurementFunction.DC_VOLTAGE: "V",
    MeasurementFunction.AC_VOLTAGE: "V",
    MeasurementFunction.DC_CURRENT: "A",
    MeasurementFunction.RESISTANCE: "ohm",
    MeasurementFunction.CONTINUITY: "ohm",
    MeasurementFunction.DIODE: "V",
    MeasurementFunction.CAPACITANCE: "F",
    MeasurementFunction.FREQUENCY: "Hz",
    MeasurementFunction.WAVEFORM: "V",
}


class SourceType(StrEnum):
    """Where a reading came from. Never mix these without labelling."""

    REAL_INSTRUMENT = "real_instrument"
    MANUAL_ENTRY = "manual_entry"
    SIMULATED = "simulated"
    IMPORTED = "imported"


class ConnectionState(StrEnum):
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    ERROR = "error"


_DESIGNATOR_RE = re.compile(r"^[A-Za-z]{1,4}[0-9]{0,4}[A-Za-z]?$")
_PIN_RE = re.compile(r"^[A-Za-z0-9_+\-]{1,12}$")


@dataclass(frozen=True, slots=True)
class ProbePoint:
    """A physical probe location on the device under test.

    ``designator`` is a reference designator (``U1``, ``K1``, ``TP3``, ``J2``) and
    ``pin`` an optional pin identifier (``16``, ``A1``, ``OUT``). ``label`` is an
    optional human description shown to the technician (``OUT1``).
    """

    designator: str
    pin: str | None = None
    label: str | None = None

    def __post_init__(self) -> None:
        if not _DESIGNATOR_RE.match(self.designator):
            raise ValueError(f"Invalid reference designator: {self.designator!r}")
        if self.pin is not None and not _PIN_RE.match(self.pin):
            raise ValueError(f"Invalid pin identifier: {self.pin!r}")

    @property
    def ref(self) -> str:
        """Compact reference such as ``U1.16`` or ``TP1``."""
        return f"{self.designator.upper()}.{self.pin}" if self.pin else self.designator.upper()

    def describe(self) -> str:
        """Human-readable description used in technician instructions."""
        base = (
            f"{self.designator.upper()} pin {self.pin}" if self.pin else self.designator.upper()
        )
        return f"{base} ({self.label})" if self.label else base


@dataclass(frozen=True, slots=True)
class MeasurementRequest:
    """A request to acquire one reading.

    ``sequence`` is a monotonically increasing number within a diagnostic session. Real
    drivers may ignore it; the simulator uses it to make readings reproducible.
    """

    function: MeasurementFunction
    positive: ProbePoint
    negative: ProbePoint
    range_hint: str = "auto"
    sequence: int = 0
    timeout_seconds: float = 10.0


@dataclass(frozen=True, slots=True)
class Uncertainty:
    """Instrument accuracy specification applicable to a reading, when known."""

    percent_of_reading: float | None = None
    digits: int | None = None
    absolute: float | None = None
    source: str | None = None


@dataclass(frozen=True, slots=True)
class Reading:
    """One acquired reading, with the original instrument response preserved."""

    function: MeasurementFunction
    value: float | None
    unit: str
    display: str
    source_type: SourceType
    overload: bool = False
    range_label: str | None = None
    continuity: bool | None = None
    uncertainty: Uncertainty | None = None
    quality: str = "ok"
    raw: dict[str, Any] = field(default_factory=dict)
    acquired_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass(frozen=True, slots=True)
class InstrumentIdentity:
    instrument_id: str
    kind: str
    manufacturer: str
    model: str
    serial_number: str | None = None
    firmware_version: str | None = None


@dataclass(frozen=True, slots=True)
class InstrumentCapabilities:
    """What the instrument can actually do. Drivers must not over-declare."""

    functions: frozenset[MeasurementFunction]
    remote_function_selection: bool
    remote_trigger: bool
    waveform_capture: bool
    channels: int = 1
    notes: str = ""

    def supports(self, function: MeasurementFunction) -> bool:
        return function in self.functions


@dataclass(frozen=True, slots=True)
class InstrumentStatus:
    state: ConnectionState
    transport: str
    detail: str = ""
    last_error: str | None = None
