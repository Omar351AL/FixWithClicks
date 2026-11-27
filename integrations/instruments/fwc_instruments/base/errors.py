"""Errors raised by instrument drivers.

Drivers must raise these (or subclasses) instead of leaking transport-specific
exceptions, so the backend can normalise failures and report them to the model and
the technician consistently.
"""


class InstrumentError(Exception):
    """Base class for all instrument failures."""


class InstrumentNotConnectedError(InstrumentError):
    """The instrument is not connected, or the connection was lost."""


class UnsupportedFunctionError(InstrumentError):
    """The requested measurement function is not in the instrument's declared capabilities."""


class ProbeLocationError(InstrumentError):
    """A probe location cannot be resolved (for example, an unknown designator or pin)."""


class UnsafeMeasurementError(InstrumentError):
    """The measurement would be unsafe or meaningless in the current circuit state."""


class AcquisitionTimeoutError(InstrumentError):
    """The instrument did not produce a reading within the allotted time."""
