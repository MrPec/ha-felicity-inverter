"""Local TCP client for the Felicity WiFi stick.

Protocol (observed, same transport as the Felicity battery stick):
- Plain TCP to port 53970 on the stick.
- Client sends an ASCII command, e.g. ``wifilocalMonitor:get dev real infor``.
- Stick answers with one JSON object per device, written back to back without
  a separator: the inverter first, then one object per battery pack that the
  inverter reaches over RS485 (``Type 112``). The stick keeps the socket open
  afterwards, so the answer ends when the line goes quiet.
- Client acknowledges with a single ``.`` byte.

The stick only handles one client at a time, so every poll opens a fresh
connection and closes it again.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import json
import logging
from typing import Any

from .const import (
    ACK,
    CONNECT_TIMEOUT,
    MAX_ANSWER_BYTES,
    QUERY_DATE,
    QUERY_REALTIME,
    READ_TIMEOUT,
    TRAILING_OBJECT_TIMEOUT,
)

_LOGGER = logging.getLogger(__name__)


class FelicityError(Exception):
    """Base error."""


class FelicityConnectionError(FelicityError):
    """Stick not reachable or connection dropped."""


class FelicityProtocolError(FelicityError):
    """Stick answered with something we cannot parse."""


@dataclass(frozen=True)
class RealtimeSnapshot:
    """One realtime answer: the inverter and its battery packs by serial."""

    inverter: dict[str, Any]
    batteries: dict[str, dict[str, Any]]


def _extract_objects(buffer: bytes) -> list[bytes]:
    """Return every complete top-level JSON object in buffer, in order."""
    objects: list[bytes] = []
    depth = 0
    start = 0
    in_string = False
    escape = False
    for idx in range(len(buffer)):
        char = buffer[idx : idx + 1]
        if in_string:
            if escape:
                escape = False
            elif char == b"\\":
                escape = True
            elif char == b'"':
                in_string = False
            continue
        if char == b"{":
            if depth == 0:
                start = idx
            depth += 1
        elif depth == 0:
            continue
        elif char == b'"':
            in_string = True
        elif char == b"}":
            depth -= 1
            if depth == 0:
                objects.append(buffer[start : idx + 1])
    return objects


def _decode_object(payload: bytes) -> dict[str, Any]:
    try:
        data = json.loads(payload)
    except ValueError as err:
        raise FelicityProtocolError(
            f"Invalid JSON from stick: {payload[:120]!r}"
        ) from err
    if not isinstance(data, dict):
        raise FelicityProtocolError("Unexpected answer type")
    return data


class FelicityClient:
    """Minimal async client."""

    def __init__(self, host: str, port: int) -> None:
        self.host = host
        self.port = port
        self._lock = asyncio.Lock()

    async def _read_answer(self, reader: asyncio.StreamReader) -> list[bytes]:
        """Read until the stick stops sending after at least one object."""
        buffer = b""
        payloads: list[bytes] = []
        closed = False
        loop = asyncio.get_running_loop()
        deadline = loop.time() + READ_TIMEOUT
        while len(buffer) <= MAX_ANSWER_BYTES:
            remaining = deadline - loop.time()
            timeout = min(TRAILING_OBJECT_TIMEOUT, remaining) if payloads else remaining
            if timeout <= 0:
                break
            try:
                chunk = await asyncio.wait_for(reader.read(4096), timeout)
            except TimeoutError:
                break
            if not chunk:
                closed = True
                break
            buffer += chunk
            payloads = _extract_objects(buffer)

        if payloads:
            return payloads

        if closed:
            raise FelicityConnectionError(
                f"Connection closed by {self.host}:{self.port}"
            )
        raise FelicityConnectionError(
            f"Timeout waiting for answer from {self.host}:{self.port}"
        )

    async def _query(self, command: bytes) -> list[dict[str, Any]]:
        async with self._lock:
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, self.port), CONNECT_TIMEOUT
                )
            except (TimeoutError, OSError) as err:
                raise FelicityConnectionError(
                    f"Cannot connect to {self.host}:{self.port}: {err}"
                ) from err

            try:
                writer.write(command)
                await writer.drain()
                payloads = await self._read_answer(reader)

                try:
                    writer.write(ACK)
                    await writer.drain()
                except OSError:
                    pass
            except OSError as err:
                raise FelicityConnectionError(str(err)) from err
            finally:
                writer.close()
                try:
                    await writer.wait_closed()
                except OSError:
                    pass

        first, *trailing = payloads
        objects = [_decode_object(first)]
        for payload in trailing:
            # A garbled pack answer must not take the inverter down with it.
            try:
                objects.append(_decode_object(payload))
            except FelicityProtocolError as err:
                _LOGGER.debug("Skipping trailing object: %s", err)

        return objects

    async def async_get_realtime(self) -> RealtimeSnapshot:
        """Fetch the realtime snapshot of the inverter and its battery packs."""
        objects = await self._query(QUERY_REALTIME)
        inverter = next((o for o in objects if "DevSN" in o and "PV" in o), None)
        if inverter is None:
            raise FelicityProtocolError(
                "Realtime answer misses DevSN/PV, device type not supported"
            )
        batteries = {
            str(o["DevSN"]): o for o in objects if o.get("DevSN") and "BattList" in o
        }
        return RealtimeSnapshot(inverter=inverter, batteries=batteries)

    async def async_get_info(self) -> dict[str, Any]:
        """Fetch stick info (serial, rssi, clock)."""
        return (await self._query(QUERY_DATE))[0]
