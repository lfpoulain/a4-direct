import asyncio
import threading
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from PIL import Image

import fichero as bt
from pages import calibration_strip


def test_protocol_and_bit_order():
    page = Image.new("1", (1632, 1), 255)
    page.putpixel((0, 0), 0)
    page.putpixel((1631, 0), 0)
    for d in range(6):
        assert bt.raster(page, d) == (
            bytes.fromhex("10fffe01 10ff100301 1b4000 10ff1000") + bytes([d])
            + bytes.fromhex("1b6101 1d763000 cc00 0100 80")
            + bytes(202) + bytes.fromhex("01 1050 10fffe45")
        )
    assert len(bt.raster(Image.new("1", (1632, 2323), 255), 2)) == 473926
    for invalid in [Image.new("L", page.size), Image.new("1", (100, 1)), Image.new("1", (1632, 2324))]:
        with pytest.raises(ValueError):
            bt.raster(invalid, 2)
    with pytest.raises(ValueError):
        bt.raster(page, 6)


def test_identity():
    assert bt.matches(SimpleNamespace(name="FICHERO_6181_BLE"), SimpleNamespace(local_name=None))
    assert not bt.matches(SimpleNamespace(name="A4"), SimpleNamespace(local_name="Fichero_6182"))


class Device:
    def __init__(self, flags):
        self.flags = iter(flags)
        self.tx = SimpleNamespace(
            uuid=bt.uuid("ff02"), properties=["write-without-response"], max_write_without_response_size=497,
        )
        self.rx = SimpleNamespace(uuid=bt.uuid("ff01"), properties=["notify"])
        self.flow = SimpleNamespace(uuid=bt.uuid("ff03"), properties=["notify"])
        self.services = [SimpleNamespace(uuid=bt.uuid("ff00"), characteristics=[self.tx, self.rx, self.flow])]
        self.writes = []
        self.stop_notify = AsyncMock()
        self.fail = False

    async def start_notify(self, char, callback):
        if char is self.flow:
            self.grant = callback
            callback(char, b"\x01\x07")
            callback(char, b"\x02\xb9\x00")
        else:
            assert char is self.rx
            self.reply = callback

    async def write_gatt_char(self, target, part, response):
        assert target is self.tx and not response
        if part == bytes.fromhex("10ff40"):
            self.reply(self.rx, b"OK")
            self.reply(self.rx, next(self.flags))
        elif part == bytes.fromhex("10ff50f1"):
            self.reply(self.rx, b"\x03\x63")
        else:
            self.writes.append(part)
            if self.fail:
                raise OSError("disconnected")
            if len(self.writes) % 3 == 0:
                self.grant(self.flow, b"\x01\x03")


def simulate(monkeypatch, client):
    @asynccontextmanager
    async def connect(address):
        link = bt.Connection(client)
        await client.start_notify(client.rx, link.receive)
        yield link

    monkeypatch.setattr(bt, "connect", connect)
    monkeypatch.setattr(asyncio, "sleep", AsyncMock())


def test_roll_checks_status_between_pages(monkeypatch):
    client = Device([b"\x00", b"\x01", b"\x00", b"\x00", b"\x00"])
    simulate(monkeypatch, client)
    pages = [calibration_strip()] * 2
    progress = []
    count = asyncio.run(bt.send("test", pages, 2, lambda i, p: progress.append((i, p)), threading.Event()))
    assert count == 2 and b"".join(client.writes) == bt.raster(pages[0], 2) * 2
    assert max(map(len, client.writes)) == 182
    assert progress[-1] == (1, 100)
    assert client.stop_notify.await_count == 2


def test_credits_require_both_notifications():
    async def check():
        flow = bt.Flow()
        flow.receive(None, b"\x01\x01")
        assert not flow.ready.is_set()
        flow.receive(None, b"\x02\xb9\x00")
        assert await flow.take() == 182 and not flow.ready.is_set()
        flow.receive(None, b"\x01\x03")
        assert flow.ready.is_set() and flow.credits == 3

    asyncio.run(check())


@pytest.mark.parametrize("status", [1, 2, 4, 16, 64, 128])
def test_preflight_sends_no_pixels(monkeypatch, status):
    client = Device([bytes([status])])
    simulate(monkeypatch, client)
    with pytest.raises(ValueError):
        asyncio.run(bt.send("test", [calibration_strip()], 2, lambda *_: None, threading.Event()))
    assert client.writes == []


@pytest.mark.parametrize("failure", ["link", "paper", "unknown"])
def test_never_retry_uncertain_page(monkeypatch, failure):
    client = Device([b"\x00", b"\x04" if failure == "paper" else b"\xff"])
    client.fail = failure == "link"
    simulate(monkeypatch, client)
    page = calibration_strip()
    with pytest.raises(ValueError, match="Vérifiez le papier"):
        asyncio.run(bt.send("test", [page, page], 2, lambda *_: None, threading.Event()))
    if client.fail:
        assert len(client.writes) == 1
    else:
        assert b"".join(client.writes) == bt.raster(page, 2)


def test_status_only_and_stop_between_sheets(monkeypatch):
    client = Device([b"\x00", b"\x00", b"\x00"])
    simulate(monkeypatch, client)
    assert asyncio.run(bt.inspect_printer("test")).battery == 99 and not client.writes
    stop = threading.Event()
    count = asyncio.run(bt.send("test", [calibration_strip()] * 2, 2, lambda i, p: stop.set(), stop))
    assert count == 1
