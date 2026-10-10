"""Small MIDI-note synthesizer for CyberCAM DMS alert melodies."""

import argparse
import math
import os
import re
import shutil
import struct
import subprocess
import tempfile
import time
import wave
from pathlib import Path


SAMPLE_RATE = 48000
DEVICE = "hw:0,0"

# MIDI notes: C5-E5-G5 is a friendly warning chime.  The higher A-minor
# figure is more urgent while remaining less harsh than a square-wave alarm.
PATTERNS = {
    1: ((72, 0.14), (None, 0.06), (76, 0.14), (None, 0.06), (79, 0.32)),
    2: ((81, 0.16), (None, 0.05), (84, 0.16), (None, 0.05),
        (88, 0.18), (None, 0.08), (84, 0.16), (None, 0.05), (81, 0.34)),
}


def midi_frequency(note):
    return 440.0 * (2.0 ** ((note - 69) / 12.0))


def _append_note(samples, note, duration, amplitude):
    count = int(SAMPLE_RATE * duration)
    if note is None:
        samples.extend(b"\0\0\0\0" * count)
        return
    frequency = midi_frequency(note)
    attack = max(1, int(SAMPLE_RATE * 0.012))
    release = max(1, int(SAMPLE_RATE * min(0.08, duration * 0.35)))
    for index in range(count):
        phase = 2.0 * math.pi * frequency * index / SAMPLE_RATE
        # Sine harmonics give a compact bell/electric-piano-like timbre.
        tone = (math.sin(phase) + 0.24 * math.sin(2.0 * phase)
                + 0.08 * math.sin(3.0 * phase)) / 1.32
        envelope = min(1.0, index / attack, (count - index) / release)
        envelope *= math.exp(-1.5 * index / max(1, count))
        value = int(32767 * amplitude * envelope * tone)
        samples.extend(struct.pack("<hh", value, value))


def write_pattern(path, level):
    samples = bytearray()
    amplitude = 0.42 if level == 1 else 0.55
    for note, duration in PATTERNS[level]:
        _append_note(samples, note, duration, amplitude)
    with wave.open(str(path), "wb") as output:
        output.setnchannels(2)
        output.setsampwidth(2)
        output.setframerate(SAMPLE_RATE)
        output.writeframes(samples)


class _GpioFallback:
    def __init__(self):
        import board
        from digitalio import DigitalInOut, Direction

        self.pin = DigitalInOut(board.BEEP)
        self.pin.direction = Direction.OUTPUT
        self.pin.value = False

    def alert(self, level):
        # The GPIO device may only click on passive-buzzer hardware, but it
        # remains useful if ALSA is unavailable.
        self.pin.value = True
        time.sleep(0.12 if level == 1 else 0.25)
        self.pin.value = False

    def close(self):
        self.pin.value = False
        self.pin.deinit()


class SynthAlert:
    def __init__(self, volume=73):
        self.volume = max(0, min(100, int(volume)))
        self.muted = False
        self.process = None
        self.fallback = None
        self.previous_volume = self._get_volume()
        uid = getattr(os, "geteuid", lambda: 0)()
        self.paths = {
            level: Path(tempfile.gettempdir())
            / "driver-dms-alert-{}-{}.wav".format(uid, level)
            for level in PATTERNS
        }
        if shutil.which("aplay"):
            for level, path in self.paths.items():
                write_pattern(path, level)
            self._set_volume(self.volume)
        else:
            self.fallback = _GpioFallback()

    @staticmethod
    def _get_volume():
        if not shutil.which("amixer"):
            return None
        result = subprocess.run(
            ["amixer", "sget", "PCM"], capture_output=True, text=True, check=False)
        matches = re.findall(r"\[(\d+)%\]", result.stdout)
        return int(matches[-1]) if matches else None

    @staticmethod
    def _set_volume(volume):
        if shutil.which("amixer"):
            subprocess.run(
                ["amixer", "-q", "sset", "PCM", "{}%".format(volume), "unmute"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)

    def alert(self, level):
        if self.muted:
            return
        level = 2 if level >= 2 else 1
        if self.fallback is not None:
            self.fallback.alert(level)
            return
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
        self.process = subprocess.Popen(
            ["aplay", "-q", "-D", DEVICE, str(self.paths[level])],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def set_muted(self, muted):
        self.muted = bool(muted)
        if self.muted and self.process is not None and self.process.poll() is None:
            self.process.terminate()

    def toggle_muted(self):
        self.set_muted(not self.muted)
        return self.muted

    def update(self, _now):
        # Kept as a no-op so the camera loop stays compatible and non-blocking.
        return

    def close(self):
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                self.process.kill()
        if self.fallback is not None:
            self.fallback.close()
        if self.previous_volume is not None:
            self._set_volume(self.previous_volume)


def main():
    parser = argparse.ArgumentParser(description="Test CyberCAM DMS alert melodies")
    parser.add_argument("--volume", type=int, default=73)
    parser.add_argument("--level", type=int, choices=(1, 2))
    args = parser.parse_args()
    alert = SynthAlert(args.volume)
    try:
        levels = (args.level,) if args.level else (1, 2)
        for level in levels:
            print("Playing {} melody at {}%".format(
                "warning" if level == 1 else "danger", alert.volume), flush=True)
            alert.alert(level)
            time.sleep(1.5)
    finally:
        alert.close()


if __name__ == "__main__":
    main()
