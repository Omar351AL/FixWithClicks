"""FixWithClicks instrument abstraction layer.

This package defines the contract every measuring instrument driver must implement
(real, simulated or manual) and the transport interfaces that drivers use to talk to
hardware. It deliberately has no third-party dependencies so it can be reused by the
backend, the simulator and a future local hardware bridge.
"""

from fwc_instruments.base.errors import (
    InstrumentError,
    InstrumentNotConnectedError,
    ProbeLocationError,
    UnsupportedFunctionError,
)
from fwc_instruments.base.instrument import Instrument
from fwc_instruments.base.types import (
    ConnectionState,
    InstrumentCapabilities,
    InstrumentIdentity,
    InstrumentStatus,
    MeasurementFunction,
    MeasurementRequest,
    ProbePoint,
    Reading,
    SourceType,
    Uncertainty,
)

__all__ = [
    "ConnectionState",
    "Instrument",
    "InstrumentCapabilities",
    "InstrumentError",
    "InstrumentIdentity",
    "InstrumentNotConnectedError",
    "InstrumentStatus",
    "MeasurementFunction",
    "MeasurementRequest",
    "ProbeLocationError",
    "ProbePoint",
    "Reading",
    "SourceType",
    "Uncertainty",
    "UnsupportedFunctionError",
]
