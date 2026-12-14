"""Tests for the TCP client against a fake stick on localhost."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

import pytest

from custom_components.felicity_inverter import client as client_module
from custom_components.felicity_inverter.client import (
    FelicityClient,
    FelicityConnectionError,
    FelicityProtocolError,
    RealtimeSnapshot,
    _decode_object,
    _extract_objects,
)
from custom_components.felicity_inverter.const import ACK, QUERY_DATE, QUERY_REALTIME

from .common import (
    INVERTER_RAW,
    INVERTER_SERIAL,
    PACK_RAW,
    PACK_SERIAL,
    STICK_INFO_RAW,
    inverter,
    pack,
)

LOCALHOST = "127.0.0.1"
FAST_TRAILING_TIMEOUT = 0.05
FAST_READ_TIMEOUT = 0.2
CHUNK_GAP = 0.005
ACK_WAIT = 1.0

pytestmark = pytest.mark.usefixtures("socket_enabled", "fast_timeouts")


@pytest.fixture
def fast_timeouts(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the quiet-line and read deadlines short."""
    monkeypatch.setattr(client_module, "TRAILING_OBJECT_TIMEOUT", FAST_TRAILING_TIMEOUT)
    monkeypatch.setattr(client_module, "READ_TIMEOUT", FAST_READ_TIMEOUT)


@dataclass
class FakeStick:
    """Records what one client connection sent."""

    port: int = 0
    commands: list[bytes] = field(default_factory=list)
    acks: list[bytes] = field(default_factory=list)
    acked: asyncio.Event = field(default_factory=asyncio.Event)


@asynccontextmanager
async def fake_stick(chunks: list[bytes], close_after_answer: bool = False) -> AsyncIterator[FakeStick]:
    """Serve the chunks a few milliseconds apart, like the real stick."""
    stick = FakeStick()

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        stick.commands.append(await reader.read(4096))
        for chunk in chunks:
            writer.write(chunk)
            await writer.drain()
            await asyncio.sleep(CHUNK_GAP)

        if not close_after_answer:
            stick.acks.append(await reader.read(4096))
            stick.acked.set()

        writer.close()

    server = await asyncio.start_server(handle, LOCALHOST, 0)
    stick.port = server.sockets[0].getsockname()[1]
    async with server:
        yield stick


def make_client(stick: FakeStick) -> FelicityClient:
    return FelicityClient(LOCALHOST, stick.port)


class TestExtractObjects:
    def test_returns_back_to_back_objects_in_order(self) -> None:
        assert _extract_objects(INVERTER_RAW + PACK_RAW) == [INVERTER_RAW, PACK_RAW]

    def test_returns_single_object(self) -> None:
        assert _extract_objects(INVERTER_RAW) == [INVERTER_RAW]

    def test_drops_incomplete_trailing_object(self) -> None:
        assert _extract_objects(INVERTER_RAW + PACK_RAW[:-1]) == [INVERTER_RAW]

    def test_returns_nothing_for_incomplete_first_object(self) -> None:
        assert _extract_objects(INVERTER_RAW[:-1]) == []

    def test_returns_nothing_for_empty_buffer(self) -> None:
        assert _extract_objects(b"") == []

    def test_keeps_nested_objects_inside_their_parent(self) -> None:
        nested = b'{"a":{"b":{"c":1}},"d":2}'

        assert _extract_objects(nested + nested) == [nested, nested]

    def test_ignores_braces_and_escaped_quotes_inside_strings(self) -> None:
        tricky = b'{"a":"}{\\"}","b":"\\\\"}'

        assert _extract_objects(tricky + b'{"c":1}') == [tricky, b'{"c":1}']

    def test_ignores_noise_between_objects(self) -> None:
        assert _extract_objects(b'x"}\r\n{"a":1}\r\n"{"b":2}') == [b'{"a":1}', b'{"b":2}']


class TestDecodeObject:
    def test_returns_decoded_dict(self) -> None:
        assert _decode_object(b'{"Type":112,"BattList":[[51840,null]]}') == {
            "Type": 112,
            "BattList": [[51840, None]],
        }

    def test_raises_protocol_error_on_invalid_json(self) -> None:
        with pytest.raises(FelicityProtocolError, match="Invalid JSON"):
            _decode_object(b'{"Type":}')


class TestQuery:
    async def test_reads_objects_split_across_chunks_and_acknowledges(self) -> None:
        answer = INVERTER_RAW + PACK_RAW
        chunks = [answer[:688], answer[688:845], answer[845:]]
        async with fake_stick(chunks) as stick:
            objects = await make_client(stick)._query(QUERY_REALTIME)
            await asyncio.wait_for(stick.acked.wait(), ACK_WAIT)

        assert objects == [inverter(), pack()]
        assert stick.commands == [QUERY_REALTIME]
        assert stick.acks == [ACK]

    async def test_returns_what_arrived_when_stick_closes_the_socket(self) -> None:
        async with fake_stick([INVERTER_RAW], close_after_answer=True) as stick:
            objects = await make_client(stick)._query(QUERY_REALTIME)

        assert objects == [inverter()]

    async def test_drops_pack_that_never_completes(self) -> None:
        async with fake_stick([INVERTER_RAW, PACK_RAW[:100]]) as stick:
            objects = await make_client(stick)._query(QUERY_REALTIME)

        assert objects == [inverter()]

    async def test_stops_reading_past_the_size_limit(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(client_module, "MAX_ANSWER_BYTES", len(INVERTER_RAW) - 1)
        async with fake_stick([INVERTER_RAW, PACK_RAW]) as stick:
            objects = await make_client(stick)._query(QUERY_REALTIME)

        assert objects == [inverter()]

    async def test_skips_malformed_pack_and_keeps_the_inverter(self) -> None:
        async with fake_stick([INVERTER_RAW + b'{"Type":112,"BattList":}' + PACK_RAW]) as stick:
            objects = await make_client(stick)._query(QUERY_REALTIME)

        assert objects == [inverter(), pack()]

    async def test_raises_connection_error_when_stick_stays_silent(self) -> None:
        async with fake_stick([]) as stick:
            with pytest.raises(FelicityConnectionError, match="Timeout waiting for answer"):
                await make_client(stick)._query(QUERY_REALTIME)

    async def test_raises_connection_error_when_first_object_never_completes(self) -> None:
        async with fake_stick([INVERTER_RAW[:-1]]) as stick:
            with pytest.raises(FelicityConnectionError, match="Timeout waiting for answer"):
                await make_client(stick)._query(QUERY_REALTIME)

    async def test_raises_connection_error_when_stick_closes_without_answer(self) -> None:
        async with fake_stick([], close_after_answer=True) as stick:
            with pytest.raises(FelicityConnectionError, match="Connection closed by"):
                await make_client(stick)._query(QUERY_REALTIME)

    async def test_raises_connection_error_when_port_is_closed(self) -> None:
        async with fake_stick([]) as stick:
            closed_port = stick.port

        with pytest.raises(FelicityConnectionError, match="Cannot connect"):
            await FelicityClient(LOCALHOST, closed_port)._query(QUERY_REALTIME)

    async def test_raises_protocol_error_on_malformed_object(self) -> None:
        async with fake_stick([b'{"DevSN":}']) as stick:
            with pytest.raises(FelicityProtocolError, match="Invalid JSON"):
                await make_client(stick)._query(QUERY_REALTIME)


class TestAsyncGetRealtime:
    @pytest.mark.parametrize(
        "answer",
        [INVERTER_RAW + PACK_RAW, PACK_RAW + INVERTER_RAW],
        ids=["inverter first", "pack first"],
    )
    async def test_returns_inverter_and_packs_by_serial(self, answer: bytes) -> None:
        async with fake_stick([answer]) as stick:
            snapshot = await make_client(stick).async_get_realtime()

        assert snapshot == RealtimeSnapshot(inverter=inverter(), batteries={PACK_SERIAL: pack()})
        assert snapshot.inverter["DevSN"] == INVERTER_SERIAL

    async def test_returns_no_batteries_for_inverter_only_answer(self) -> None:
        async with fake_stick([INVERTER_RAW]) as stick:
            snapshot = await make_client(stick).async_get_realtime()

        assert snapshot == RealtimeSnapshot(inverter=inverter(), batteries={})

    async def test_keeps_every_pack_of_a_multi_pack_answer(self) -> None:
        second_serial = b"000000000000000003"
        second_pack = PACK_RAW.replace(PACK_SERIAL.encode(), second_serial)
        async with fake_stick([INVERTER_RAW + PACK_RAW + second_pack]) as stick:
            snapshot = await make_client(stick).async_get_realtime()

        assert list(snapshot.batteries) == [PACK_SERIAL, second_serial.decode()]

    @pytest.mark.parametrize(
        "anonymous_pack",
        [
            b'{"Type":112,"BattList":[[51840,null],[-13,null]]}',
            b'{"Type":112,"DevSN":"","BattList":[[51840,null],[-13,null]]}',
        ],
        ids=["no serial", "empty serial"],
    )
    async def test_ignores_pack_without_serial(self, anonymous_pack: bytes) -> None:
        async with fake_stick([INVERTER_RAW + anonymous_pack]) as stick:
            snapshot = await make_client(stick).async_get_realtime()

        assert snapshot.batteries == {}

    async def test_raises_protocol_error_when_only_a_pack_answers(self) -> None:
        async with fake_stick([PACK_RAW]) as stick:
            with pytest.raises(FelicityProtocolError, match="misses DevSN/PV"):
                await make_client(stick).async_get_realtime()


class TestAsyncGetInfo:
    async def test_returns_stick_info(self) -> None:
        async with fake_stick([STICK_INFO_RAW]) as stick:
            info = await make_client(stick).async_get_info()

        assert info["rssi"] == -45
        assert info["version"] == "2.13"
        assert stick.commands == [QUERY_DATE]
