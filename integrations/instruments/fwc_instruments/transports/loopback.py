"""In-memory transport for protocol-parser tests. It never touches hardware."""

from __future__ import annotations

import asyncio

from fwc_instruments.transports.base import Transport, TransportError, TransportKind


class LoopbackTransport(Transport):
    """Bytes written by the driver are captured; test code injects bytes to be read."""

    kind = TransportKind.IN_PROCESS

    def __init__(self) -> None:
        self._open = False
        self._rx: asyncio.Queue[bytes] = asyncio.Queue()
        self.written: list[bytes] = []

    @property
    def is_open(self) -> bool:
        return self._open

    async def open(self) -> None:
        self._open = True

    async def close(self) -> None:
        self._open = False

    def inject(self, data: bytes) -> None:
        """Queue bytes that the next ``read`` calls will return."""
        self._rx.put_nowait(data)

    async def write(self, data: bytes) -> None:
        if not self._open:
            raise TransportError("Transport is closed")
        self.written.append(bytes(data))

    async def read(self, max_bytes: int, timeout_seconds: float) -> bytes:
        if not self._open:
            raise TransportError("Transport is closed")
        try:
            chunk = await asyncio.wait_for(self._rx.get(), timeout=timeout_seconds)
        except TimeoutError:
            return b""
        if len(chunk) > max_bytes:
            self._rx.put_nowait(chunk[max_bytes:])
            chunk = chunk[:max_bytes]
        return chunk
