"""BLE vibration band link: K230 (BlueZ central) -> ESP32 DMS band.

The DMS camera loop must never wait for Bluetooth.  ``BleBand.send`` only
stores the latest command; a background thread owns the asyncio loop, keeps
the band connected (scan, connect, reconnect) and writes the command.

Protocol (first byte written to CMD_UUID): 0 stop, 1 warning, 2 danger, 9 test.
"""

import argparse
import asyncio
import threading
import time
from dataclasses import dataclass

SERVICE_UUID = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
CMD_UUID = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"
STOP, WARNING, DANGER, TEST = 0, 1, 2, 9


@dataclass
class BandSettings:
    enabled: bool = True
    name: str = "CyberCAM-DMS-Band"
    address: str | None = None
    danger_repeat_sec: float = 3.0


def load_band_settings(values):
    """Validate the optional ``ble_band`` block of settings.json."""
    values = dict(values or {})
    settings = BandSettings(
        enabled=bool(values.get("enabled", True)),
        name=str(values.get("name") or BandSettings.name),
        address=(str(values["address"]).upper() if values.get("address") else None),
        danger_repeat_sec=float(values.get("danger_repeat_sec", 3.0)),
    )
    if settings.danger_repeat_sec < 1.0:
        raise ValueError("ble_band.danger_repeat_sec must be >= 1.0")
    return settings


class BandAlertPolicy:
    """Turn DMS state changes into band commands (hardware independent)."""

    def __init__(self, danger_repeat_sec=3.0):
        self.danger_repeat_sec = float(danger_repeat_sec)
        self.last_state = None
        self.last_danger = None

    def update(self, now, state, events):
        command = None
        if events:
            command = DANGER if max(level for _, level in events) >= 2 else WARNING
        elif state == "DANGER":
            if self.last_danger is not None and now - self.last_danger >= self.danger_repeat_sec:
                command = DANGER
        elif self.last_state in ("WARNING", "DANGER") and state not in ("WARNING", "DANGER"):
            command = STOP
        if command == DANGER:
            self.last_danger = now
        elif state != "DANGER":
            self.last_danger = None
        self.last_state = state
        return command

    def reset(self):
        self.last_state = None
        self.last_danger = None


class BleBand:
    def __init__(self, settings, log=print):
        self.settings = settings
        self.log = log
        self.status = "OFF" if not settings.enabled else "SEARCH"
        self._pending = None
        self._lock = threading.Lock()
        self._wake = None
        self._loop = None
        self._stop = False
        self._thread = None
        if settings.enabled:
            self._thread = threading.Thread(target=self._run, name="ble-band", daemon=True)
            self._thread.start()

    @property
    def connected(self):
        return self.status == "ON"

    def send(self, command):
        if self._thread is None or command is None:
            return
        with self._lock:
            self._pending = int(command)
        loop, wake = self._loop, self._wake
        if loop is not None and wake is not None:
            loop.call_soon_threadsafe(wake.set)

    def close(self, timeout=3.0):
        if self._thread is None:
            return
        self.send(STOP)
        self._stop = True
        loop, wake = self._loop, self._wake
        if loop is not None and wake is not None:
            loop.call_soon_threadsafe(wake.set)
        self._thread.join(timeout)

    def _take(self):
        with self._lock:
            command, self._pending = self._pending, None
        return command

    def _run(self):
        try:
            import bleak  # noqa: F401
        except ImportError:
            self.status = "NO BLEAK"
            self.log("DMS band: python3-bleak not installed, band disabled", flush=True)
            return
        asyncio.run(self._main())

    async def _find(self):
        from bleak import BleakScanner

        if self.settings.address:
            return await BleakScanner.find_device_by_address(self.settings.address, timeout=8.0)

        def match(device, adv):
            uuids = [u.lower() for u in (adv.service_uuids or [])]
            return SERVICE_UUID in uuids or (adv.local_name or device.name) == self.settings.name

        return await BleakScanner.find_device_by_filter(match, timeout=8.0)

    async def _main(self):
        from bleak import BleakClient

        self._loop = asyncio.get_running_loop()
        self._wake = asyncio.Event()
        backoff = 2.0
        while not self._stop:
            self.status = "SEARCH"
            try:
                device = await self._find()
                if device is None:
                    raise RuntimeError("band not found")
                disconnected = asyncio.Event()
                async with BleakClient(
                        device, disconnected_callback=lambda _c: self._loop.call_soon_threadsafe(disconnected.set),
                        timeout=10.0) as client:
                    self.status = "ON"
                    backoff = 2.0
                    self.log("DMS band: connected {}".format(device.address), flush=True)
                    while not self._stop and not disconnected.is_set():
                        try:
                            await asyncio.wait_for(self._wake.wait(), timeout=1.0)
                        except asyncio.TimeoutError:
                            pass
                        self._wake.clear()
                        command = self._take()
                        if command is not None:
                            await client.write_gatt_char(CMD_UUID, bytes([command]), response=True)
                self.log("DMS band: disconnected", flush=True)
            except Exception as error:  # Bluetooth must never stop the DMS loop.
                if self.status == "ON" and not self._stop:
                    self.log("DMS band: link lost ({})".format(type(error).__name__), flush=True)
                self.status = "SEARCH"
                # Drop stale commands: an old alert should not fire on reconnect.
                self._take()
                await asyncio.sleep(backoff)
                backoff = min(backoff * 1.5, 15.0)
        self.status = "OFF"


def main():
    parser = argparse.ArgumentParser(description="Test the DMS BLE vibration band")
    parser.add_argument("--address")
    parser.add_argument("--name", default=BandSettings.name)
    parser.add_argument("--level", type=int, choices=(0, 1, 2, 9), default=None)
    args = parser.parse_args()
    band = BleBand(BandSettings(name=args.name, address=args.address))
    deadline = time.monotonic() + 30
    while not band.connected and time.monotonic() < deadline and band.status != "NO BLEAK":
        time.sleep(0.2)
    print("band status:", band.status, flush=True)
    if band.connected:
        for level in ((args.level,) if args.level is not None else (WARNING, DANGER)):
            print("send", level, flush=True)
            band.send(level)
            time.sleep(3.5)
    band.close()


if __name__ == "__main__":
    main()
