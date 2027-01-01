"""Windows BLE transport for the Fichero 6181, independent of the desktop interface."""

import asyncio
import re
import struct
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass

from bleak import BleakClient, BleakScanner

WIDTH, HEIGHT = 1632, 2323
INVERT = bytes(range(255, -1, -1))
NAME = re.compile(r"FICHERO[ _-]?6181(?:[ _-]?BLE)?", re.I)
ADDRESS = re.compile(r"(?:[A-F0-9]{2}:){5}[A-F0-9]{2}", re.I)


def raster(image, density):
    """Fichero initialization, density, centered GS v 0, packed black dots and trailer."""
    if image.mode != "1" or image.width != WIDTH or not 1 <= image.height <= HEIGHT:
        raise ValueError("Format de page incompatible avec la Fichero.")
    if density not in range(6):
        raise ValueError("La densité doit être comprise entre 0 et 5.")
    return (
        bytes.fromhex("10fffe01 10ff100301 1b4000 10ff1000")
        + bytes([density]) + bytes.fromhex("1b6101 1d763000")
        + struct.pack("<HH", WIDTH // 8, image.height)
        + image.tobytes().translate(INVERT) + bytes.fromhex("1050 10fffe45")
    )


def matches(device, advertisement):
    name = advertisement.local_name or device.name or ""
    return bool(NAME.fullmatch(name.strip()))


async def discover():
    devices = await BleakScanner.discover(timeout=6, return_adv=True)
    found = [(device.address.upper(), ad.rssi) for device, ad in devices.values() if matches(device, ad)]
    return sorted(found, key=lambda item: item[1], reverse=True)


def uuid(code):
    return f"0000{code}-0000-1000-8000-00805f9b34fb"


@dataclass(frozen=True)
class Status:
    flags: int
    battery: int | None = None

    @property
    def alert(self):
        for mask, label in ((2, "Capot ouvert"), (4, "Papier manquant"), (0x50, "Tête trop chaude")):
            if self.flags & mask:
                return label
        return ""

    @property
    def busy(self):
        return bool(self.flags & 1)

    @property
    def label(self):
        parts = [self.alert or ("Impression en cours" if self.busy else "Prête")]
        if self.battery is not None:
            parts.append(f"Batterie {self.battery} %")
        if self.flags & 32:
            parts.append("En charge")
        elif self.flags & 8:
            parts.append("Batterie faible")
        return "  ·  ".join(parts)


class Flow:
    """FF03 controls both the window of writable packets and the printer's MTU."""

    def __init__(self):
        self.credits = self.mtu = 0
        self.ready = asyncio.Event()

    def receive(self, sender, payload):
        if len(payload) == 2 and payload[0] == 1:
            self.credits = min(255, self.credits + payload[1])
        elif len(payload) == 3 and payload[0] == 2:
            mtu = int.from_bytes(payload[1:], "little")
            if mtu >= 23:
                self.mtu = mtu
        if self.credits and self.mtu:
            self.ready.set()

    async def take(self):
        try:
            async with asyncio.timeout(8):
                await self.ready.wait()
        except TimeoutError as exc:
            raise ValueError("La Fichero ne donne plus de crédit d’envoi (FF03).") from exc
        self.credits -= 1
        if not self.credits:
            self.ready.clear()
        return self.mtu - 3


class Connection:
    def __init__(self, client):
        self.client = client
        self.pending = None
        services = list(client.services)
        for service, write, notify in (("ff00", "ff02", "ff01"), ("18f0", "2af1", "2af0")):
            group = [s for s in services if s.uuid.lower() == uuid(service)]
            if not group:
                continue
            if len(group) != 1:
                break
            chars = group[0].characteristics

            def find(code, prop, optional=False, chars=chars):
                found = [c for c in chars if c.uuid.lower() == uuid(code)]
                if not found and optional:
                    return None
                if len(found) != 1 or prop not in found[0].properties:
                    raise ValueError(f"Canal Bluetooth {code.upper()} absent ou ambigu.")
                return found[0]

            self.tx = find(write, "write-without-response")
            self.rx = find(notify, "notify")
            self.flow_char = find("ff03", "notify", optional=True) if service == "ff00" else None
            return
        raise ValueError("Profil Bluetooth de la Fichero 6181 non reconnu.")

    def receive(self, sender, payload):
        if sender.uuid != self.rx.uuid or self.pending is None or self.pending.done():
            return
        # These asynchronous print acknowledgements are not replies to a status request.
        if payload not in (b"OK", b"\xaa", b"\xfb\x00", b"\xfb\x02"):
            self.pending.set_result(bytes(payload))

    async def query(self, command, timeout):
        self.pending = asyncio.get_running_loop().create_future()
        try:
            async with asyncio.timeout(timeout):
                await self.client.write_gatt_char(self.tx, bytes.fromhex(command), response=False)
                return await self.pending
        finally:
            self.pending = None

    async def status(self, battery=False):
        raw = await self.query("10 ff 40", 6)
        if len(raw) != 1 or raw[0] & 0x80:
            raise ValueError("Réponse de la Fichero non reconnue.")
        level = None
        if battery:
            with suppress(TimeoutError):
                data = await self.query("10 ff 50 f1", 2)
                if len(data) == 2 and data[1] <= 100:
                    level = data[1]
        return Status(raw[0], level)

    async def write(self, data, progress):
        flow = None
        limit = min(512, self.tx.max_write_without_response_size)
        if limit < 1:
            raise ValueError("Taille de paquet Bluetooth incorrecte.")
        if self.flow_char:
            flow = Flow()
            await self.client.start_notify(self.flow_char, flow.receive)
        pos = last = 0
        try:
            while pos < len(data):
                size = min(limit, await flow.take() if flow else 180)
                part = data[pos:pos + size]
                await self.client.write_gatt_char(self.tx, part, response=False)
                pos += len(part)
                percent = pos * 100 // len(data)
                if percent != last:
                    progress(percent)
                    last = percent
                if not flow:
                    await asyncio.sleep(0.012)
        finally:
            if flow:
                with suppress(Exception):
                    await self.client.stop_notify(self.flow_char)

    async def print_page(self, data, progress):
        before = await self.status()
        if before.alert or before.busy:
            raise ValueError(before.label + ". Aucun envoi pour cette page.")
        try:
            # Never repeat a transfer once it could have reached the printer.
            async with asyncio.timeout(420):
                await self.write(data, progress)
            await asyncio.sleep(1)
            async with asyncio.timeout(15):
                while True:
                    after = await self.status()
                    if after.alert:
                        raise ValueError(after.alert)
                    if not after.busy:
                        return
                    await asyncio.sleep(0.35)
        except Exception as exc:
            detail = str(exc) if isinstance(exc, ValueError) else "Fin d’impression non confirmée"
            raise ValueError(detail + ". Vérifiez le papier avant de relancer.") from exc


@asynccontextmanager
async def connect(address):
    if not ADDRESS.fullmatch(address):
        raise ValueError("Sélectionnez une Fichero 6181.")
    device = await BleakScanner.find_device_by_filter(
        lambda dev, ad: dev.address.upper() == address.upper() and matches(dev, ad), timeout=7,
    )
    if not device:
        raise ValueError("Fichero introuvable. Allumez-la et déconnectez les autres appareils.")
    client = BleakClient(device, timeout=15)
    try:
        async with asyncio.timeout(25):
            await client.connect()
            link = Connection(client)
            await client.start_notify(link.rx, link.receive)
        yield link
    finally:
        with suppress(Exception):
            async with asyncio.timeout(6):
                await client.disconnect()


async def inspect_printer(address):
    async with connect(address) as link:
        return await link.status(battery=True)


async def send(address, pages, density, progress, stop):
    """A roll uses one connection. For cut sheets the caller submits one page at a time."""
    sent = 0
    async with connect(address) as link:
        for index, page in enumerate(pages):
            if stop.is_set():
                break
            progress(index, 0)
            try:
                await link.print_page(raster(page, density), lambda percent, i=index: progress(i, percent))
            except Exception as exc:
                if isinstance(exc, ValueError):
                    reason = str(exc)
                else:
                    reason = "Lecture de l’état impossible. Vérifiez la connexion Bluetooth."
                context = f"Feuille {index + 1} sur {len(pages)}. " if len(pages) > 1 else ""
                raise ValueError(context + reason) from exc
            sent += 1
    return sent
