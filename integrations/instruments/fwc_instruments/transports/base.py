"""Byte-stream transport contract used by instrument drivers.

Drivers speak an instrument protocol over a :class:`Transport`; they never open serial
ports or sockets directly. This keeps protocol parsing testable with the loopback
transport and lets the same driver run over USB-serial, an ESP32 Wi-Fi bridge, etc.

Important: local USB/serial devices are only reachable from the technician's computer.
Transports that touch local hardware belong in the local hardware bridge
(``apps/hardware-bridge``), never in the remote backend.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from enum import StrEnum


class TransportKind(StrEnum):
    IN_PROCESS = "in_process"
    SERIAL = "serial"
    USB = "usb"
    WIFI = "wifi"
    HTTP = "http"
    MQTT = "mqtt"


class TransportError(Exception):
    """Raised for any transport-level failure (open, read, write, timeout)."""


class Transport(ABC):
    kind: TransportKind

    @property
    @abstractmethod
    def is_open(self) -> bool: ...

    @abstractmethod
    async def open(self) -> None: ...

    @abstractmethod
    async def close(self) -> None: ...

    @abstractmethod
    async def write(self, data: bytes) -> None: ...

    @abstractmethod
    async def read(self, max_bytes: int, timeout_seconds: float) -> bytes:
        """Read up to ``max_bytes``. Returns fewer bytes on timeout; never blocks forever."""
