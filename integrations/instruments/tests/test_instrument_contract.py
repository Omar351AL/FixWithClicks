import pytest

from fwc_instruments import (
    ConnectionState,
    Instrument,
    InstrumentCapabilities,
    InstrumentIdentity,
    InstrumentNotConnectedError,
    InstrumentStatus,
    MeasurementFunction,
    MeasurementRequest,
    ProbePoint,
    Reading,
    SourceType,
    UnsupportedFunctionError,
)
from fwc_instruments.transports import LoopbackTransport, TransportError


class _VoltOnly(Instrument):
    def __init__(self) -> None:
        self._state = ConnectionState.DISCONNECTED

    @property
    def identity(self) -> InstrumentIdentity:
        return InstrumentIdentity("t1", "multimeter", "Test", "V-only")

    def capabilities(self) -> InstrumentCapabilities:
        return InstrumentCapabilities(
            functions=frozenset({MeasurementFunction.DC_VOLTAGE}),
            remote_function_selection=False,
            remote_trigger=True,
            waveform_capture=False,
        )

    def status(self) -> InstrumentStatus:
        return InstrumentStatus(self._state, "in_process")

    async def connect(self) -> None:
        self._state = ConnectionState.CONNECTED

    async def disconnect(self) -> None:
        self._state = ConnectionState.DISCONNECTED

    async def _acquire(self, request: MeasurementRequest) -> Reading:
        return Reading(request.function, 1.0, "V", "1.000 V", SourceType.SIMULATED)


def _req(fn: MeasurementFunction) -> MeasurementRequest:
    return MeasurementRequest(fn, ProbePoint("U1", "16"), ProbePoint("TP1"))


async def test_acquire_requires_connection() -> None:
    inst = _VoltOnly()
    with pytest.raises(InstrumentNotConnectedError):
        await inst.acquire(_req(MeasurementFunction.DC_VOLTAGE))


async def test_acquire_rejects_undeclared_function() -> None:
    inst = _VoltOnly()
    await inst.connect()
    with pytest.raises(UnsupportedFunctionError):
        await inst.acquire(_req(MeasurementFunction.RESISTANCE))
    reading = await inst.acquire(_req(MeasurementFunction.DC_VOLTAGE))
    assert reading.value == 1.0


def test_probe_point_validation_and_formatting() -> None:
    p = ProbePoint("u1", "16", "OUT1")
    assert p.ref == "U1.16"
    assert p.describe() == "U1 pin 16 (OUT1)"
    assert ProbePoint("TP1").ref == "TP1"
    with pytest.raises(ValueError):
        ProbePoint("rm -rf /")
    with pytest.raises(ValueError):
        ProbePoint("U1", "1; DROP")


async def test_loopback_transport() -> None:
    t = LoopbackTransport()
    with pytest.raises(TransportError):
        await t.write(b"x")
    await t.open()
    await t.write(b"*IDN?\n")
    t.inject(b"ABCDEF")
    assert await t.read(4, 0.1) == b"ABCD"
    assert await t.read(10, 0.1) == b"EF"
    assert await t.read(10, 0.05) == b""
    assert t.written == [b"*IDN?\n"]
