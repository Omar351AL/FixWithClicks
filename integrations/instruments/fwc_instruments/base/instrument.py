"""Abstract instrument driver contract."""

from __future__ import annotations

from abc import ABC, abstractmethod

from fwc_instruments.base.errors import InstrumentNotConnectedError, UnsupportedFunctionError
from fwc_instruments.base.types import (
    ConnectionState,
    InstrumentCapabilities,
    InstrumentIdentity,
    InstrumentStatus,
    MeasurementRequest,
    Reading,
)


class Instrument(ABC):
    """Base class for every instrument driver (real, simulated or manual).

    Lifecycle: ``connect()`` -> ``acquire()`` (any number of times) -> ``disconnect()``.
    Implementations must:

    * report only capabilities they genuinely support;
    * raise :mod:`fwc_instruments.base.errors` exceptions, never transport exceptions;
    * label every reading with the correct :class:`~fwc_instruments.SourceType`;
    * honour ``cancel()`` for long acquisitions where the hardware allows it.
    """

    @property
    @abstractmethod
    def identity(self) -> InstrumentIdentity:
        """Static identification of the instrument."""

    @abstractmethod
    def capabilities(self) -> InstrumentCapabilities:
        """Capabilities actually available on this instrument."""

    @abstractmethod
    def status(self) -> InstrumentStatus:
        """Current connection status."""

    @abstractmethod
    async def connect(self) -> None:
        """Open the connection and verify the instrument identity."""

    @abstractmethod
    async def disconnect(self) -> None:
        """Close the connection. Must be safe to call when already disconnected."""

    @abstractmethod
    async def _acquire(self, request: MeasurementRequest) -> Reading:
        """Driver-specific acquisition. Called only after common validation."""

    async def acquire(self, request: MeasurementRequest) -> Reading:
        """Validate the request against capabilities and connection, then acquire."""
        if self.status().state is not ConnectionState.CONNECTED:
            raise InstrumentNotConnectedError(
                f"Instrument {self.identity.instrument_id} is not connected"
            )
        if not self.capabilities().supports(request.function):
            raise UnsupportedFunctionError(
                f"Instrument {self.identity.instrument_id} does not support "
                f"{request.function.value}"
            )
        return await self._acquire(request)

    async def cancel(self) -> None:  # noqa: B027 - optional hook, default no-op
        """Abort an in-progress acquisition where supported."""
