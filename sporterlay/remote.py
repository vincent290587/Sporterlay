"""Peltroller remote: a knob-and-screen remote (nRF52840) over Bluetooth LE.

The remote has a rotary knob, a button and a 240x240 screen. Sporterlay sends it a menu of
items; the remote shows them, and turning the knob on a value item or picking an action or
a choice sends a command back. Sporterlay owns all logic and formatting: the firmware never
knows what "Gear" or "Fan" means, so items can be added here without reflashing it.

Transport: Nordic UART Service (NUS). We write frames to RX (…0002), the remote notifies
frames on TX (…0003). One frame per write/notification, at most 64 bytes. In the simulator
(`--remote-sim HOST:PORT`, the firmware's PC build in Peltroller/TDD) the same frames go over
TCP, each prefixed with one length byte.

Frames, Sporterlay -> remote (`rev` = menu revision, `idx` = item index from 0):
  01 rev count                      menu starts, `count` ITEM frames follow
  02 rev idx kind n_opts label…     one item; kind 0 = value (knob adjusts), 1 = action
                                    (press runs it), 2 = choice (pick one of n_opts options)
  03 rev idx opt label…             option `opt` of choice item `idx`
  04 rev idx text…                  current value text of item `idx`
  05 text…                          status line (a confirmation, or power / HR / cadence)
Frames, remote -> Sporterlay:
  81 version                        hello (notifications on): send the whole menu again
  82 rev idx delta                  knob on a value item, delta = signed knob steps
  83 rev idx                        action item pressed
  84 rev idx opt                    choice item: option picked
A command whose rev isn't the current menu's is dropped (the menu changed under it).
Texts are ASCII (the remote's font has nothing else) and cut to MAX_TEXT characters.
"""

from __future__ import annotations

import asyncio
import logging
import sys
import threading
import unicodedata
import zlib
from dataclasses import dataclass
from typing import Callable, Optional

log = logging.getLogger(__name__)

NUS_RX = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"  # we write here
NUS_TX = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"  # the remote notifies here
DEVICE_NAME = "Peltroller"
PROTO_VERSION = 1
MAX_TEXT = 24
MAX_ITEMS = 16
MAX_OPTIONS = 16
SEND_EVERY_S = 0.1

KIND_VALUE, KIND_ACTION, KIND_CHOICE = 0, 1, 2
MENU, ITEM, OPTION, VALUE, STATUS = 0x01, 0x02, 0x03, 0x04, 0x05
HELLO, ADJUST, PRESS, CHOOSE = 0x81, 0x82, 0x83, 0x84

_ASCII = {"−": "-", "–": "-", "—": "-", "′": "'", "×": "x", "…": "...", "·": "-", "→": ">", "←": "<",
          "↑": "^", "↓": "v", "°": " deg", "±": "+/-"}


@dataclass(frozen=True)
class RemoteItem:
    key: str  # what the app dispatches on
    label: str
    kind: int
    options: tuple[str, ...] = ()


def ascii_text(text: str, limit: int = MAX_TEXT) -> bytes:
    for k, v in _ASCII.items():
        text = text.replace(k, v)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return text[:limit].encode()


def menu_rev(items: list[RemoteItem]) -> int:
    return zlib.crc32(repr([(i.label, i.kind, i.options) for i in items]).encode()) & 0xFF


def menu_frames(rev: int, items: list[RemoteItem]) -> list[bytes]:
    items = items[:MAX_ITEMS]
    frames = [bytes([MENU, rev, len(items)])]
    for idx, it in enumerate(items):
        opts = it.options[:MAX_OPTIONS]
        frames.append(bytes([ITEM, rev, idx, it.kind, len(opts)]) + ascii_text(it.label))
        frames += [bytes([OPTION, rev, idx, o]) + ascii_text(name) for o, name in enumerate(opts)]
    return frames


def value_frame(rev: int, idx: int, text: str) -> bytes:
    return bytes([VALUE, rev, idx]) + ascii_text(text)


def status_frame(text: str) -> bytes:
    return bytes([STATUS]) + ascii_text(text, 40)


def parse_command(frame: bytes) -> Optional[tuple]:
    """("hello", version) / ("adjust", rev, idx, delta) / ("press", rev, idx) /
    ("choose", rev, idx, opt), or None for anything else."""
    if not frame:
        return None
    t, n = frame[0], len(frame)
    if t == HELLO and n >= 2:
        return "hello", frame[1]
    if t == ADJUST and n >= 4:
        return "adjust", frame[1], frame[2], frame[3] - 256 if frame[3] > 127 else frame[3]
    if t == PRESS and n >= 3:
        return "press", frame[1], frame[2]
    if t == CHOOSE and n >= 4:
        return "choose", frame[1], frame[2], frame[3]
    return None


class RemoteLink:
    """Keeps a connection to the Peltroller (BLE, or TCP to the simulator) in a background
    thread with its own asyncio loop, and reconnects forever.

    The app calls publish(items, values, status) from the Qt thread (every tick); only what
    changed is sent. on_command(key, kind, arg) is called from the link thread: kind is
    "adjust" (arg = knob steps), "press" (arg = 0) or "choose" (arg = option index).
    """

    def __init__(self, on_command: Callable[[str, str, int], None], address: str = "",
                 on_address: Optional[Callable[[str], None]] = None, sim: str = ""):
        self.on_command = on_command
        self.address = address
        self.on_address = on_address
        self.sim = sim  # "host:port" of the firmware simulator instead of Bluetooth
        self.status = "Remote: starting…"
        self.connected = False
        self._lock = threading.Lock()
        self._items: list[RemoteItem] = []
        self._rev = 0
        self._values: dict[str, str] = {}
        self._status_line = ""
        self._resend = threading.Event()  # hello received: send the whole menu again
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="remote", daemon=True)
        self._thread.start()

    # ---- Qt thread -----------------------------------------------------------------------
    def publish(self, items: list[RemoteItem], values: dict[str, str], status: str) -> None:
        with self._lock:
            if items != self._items:
                self._items, self._rev = list(items), menu_rev(items)
            self._values = dict(values)
            self._status_line = status

    def close(self, timeout: float = 4.0) -> None:
        """Stop and disconnect (BlueZ keeps a connection from a dead process, and a connected
        remote stops advertising)."""
        self._stop.set()
        self._thread.join(timeout)

    # ---- link thread -----------------------------------------------------------------------
    def _run(self) -> None:
        asyncio.run(self._main())

    async def _main(self) -> None:
        if not self.sim and sys.platform.startswith("linux") and self.address:
            await self._release_stale(self.address)
        while not self._stop.is_set():
            try:
                if self.sim:
                    await self._tcp_session()
                else:
                    await self._ble_session()
            except Exception as e:  # noqa: BLE001 - any failure: report it and retry
                log.debug("Remote: session ended: %r", e)
                if self.connected:
                    log.info("Remote: disconnected (%s)", e)
                self.status = "Remote: disconnected" if self.connected else self.status
            self.connected = False
            for _ in range(30):  # 3 s, but quit promptly
                if self._stop.is_set():
                    return
                await asyncio.sleep(0.1)

    @staticmethod
    async def _release_stale(addr: str) -> None:
        try:
            proc = await asyncio.create_subprocess_exec(
                "bluetoothctl", "disconnect", addr,
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
            await asyncio.wait_for(proc.wait(), timeout=5)
        except Exception:  # noqa: BLE001
            pass  # no bluetoothctl, or not connected: nothing to release

    async def _ble_session(self) -> None:
        from bleak import BleakClient, BleakScanner

        self.status = "Remote: looking for the Peltroller"
        device = None
        if self.address:
            device = await BleakScanner.find_device_by_address(self.address, timeout=5.0)
        if device is None:
            device = await BleakScanner.find_device_by_filter(
                lambda d, ad: (ad.local_name or d.name) == DEVICE_NAME, timeout=5.0)
        if device is None:
            return
        self.status = "Remote: connecting"
        gone = asyncio.Event()
        async with BleakClient(device, disconnected_callback=lambda _c: gone.set(), timeout=15.0) as client:
            if device.address != self.address:
                self.address = device.address
                if self.on_address:
                    self.on_address(device.address)
            await client.start_notify(NUS_TX, lambda _ch, data: self._received(bytes(data)))

            async def write(frame: bytes) -> None:
                await client.write_gatt_char(NUS_RX, frame, response=False)

            await self._serve(write, gone)

    async def _tcp_session(self) -> None:
        host, _, port = self.sim.rpartition(":")
        self.status = f"Remote: connecting to the simulator ({self.sim})"
        reader, writer = await asyncio.open_connection(host or "127.0.0.1", int(port))
        gone = asyncio.Event()

        async def read() -> None:
            try:
                while True:
                    n = (await reader.readexactly(1))[0]
                    self._received(await reader.readexactly(n))
            except (asyncio.IncompleteReadError, ConnectionError):
                gone.set()

        async def write(frame: bytes) -> None:
            writer.write(bytes([len(frame)]) + frame)
            await writer.drain()

        reader_task = asyncio.create_task(read())
        try:
            await self._serve(write, gone)
        finally:
            reader_task.cancel()
            writer.close()

    async def _serve(self, write, gone: asyncio.Event) -> None:
        """Connected: push the menu, then whatever changes, until the link drops or we stop."""
        self.connected = True
        self.status = "Remote: connected"
        log.info("Remote: connected")
        sent_rev, sent_values, sent_status = None, {}, None
        while not self._stop.is_set() and not gone.is_set():
            if self._resend.is_set():
                self._resend.clear()
                sent_rev, sent_values, sent_status = None, {}, None
            with self._lock:
                items, rev, values, status = self._items, self._rev, self._values, self._status_line
            frames = []
            if rev != sent_rev and items:
                frames += menu_frames(rev, items)
                sent_rev, sent_values = rev, {}
            for idx, it in enumerate(items[:MAX_ITEMS]):
                text = values.get(it.key, "")
                if sent_values.get(idx) != text:
                    frames.append(value_frame(rev, idx, text))
                    sent_values[idx] = text
            if status != sent_status:
                frames.append(status_frame(status))
                sent_status = status
            for f in frames:
                await write(f)
            await asyncio.sleep(SEND_EVERY_S)

    def _received(self, frame: bytes) -> None:
        cmd = parse_command(frame)
        if cmd is None:
            log.debug("Remote: unknown frame %s", frame.hex())
            return
        if cmd[0] == "hello":
            log.info("Remote: hello (protocol %d)", cmd[1])
            self._resend.set()
            return
        kind, rev, idx, *arg = cmd
        with self._lock:
            items, cur = self._items, self._rev
        if rev != cur or idx >= len(items):
            log.info("Remote: %s for an old menu dropped", kind)
            return
        log.info("Remote: %s %s %s", kind, items[idx].key, arg[0] if arg else "")
        self.on_command(items[idx].key, kind, arg[0] if arg else 0)
