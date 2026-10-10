"""Non-blocking Linux input reader for the CyberCAM cts128 touch panel."""

import os
import struct


EV_SYN = 0
EV_KEY = 1
EV_ABS = 3
SYN_REPORT = 0
BTN_TOUCH = 330
ABS_X = 0
ABS_Y = 1
ABS_MT_POSITION_X = 53
ABS_MT_POSITION_Y = 54
ABS_MT_TRACKING_ID = 57
INPUT_EVENT = struct.Struct("llHHI")


class TouchInput:
    def __init__(self, path="/dev/input/event0"):
        self.fd = None
        self.buffer = bytearray()
        self.x = None
        self.y = None
        self.pressed = False
        self.was_pressed = False
        try:
            self.fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        except OSError as error:
            print("Touch disabled: {}".format(error), flush=True)

    def poll(self):
        taps = []
        if self.fd is None:
            return taps
        while True:
            try:
                chunk = os.read(self.fd, INPUT_EVENT.size * 32)
            except BlockingIOError:
                break
            except OSError as error:
                print("Touch read failed: {}".format(error), flush=True)
                self.close()
                break
            if not chunk:
                break
            self.buffer.extend(chunk)
        while len(self.buffer) >= INPUT_EVENT.size:
            raw = self.buffer[:INPUT_EVENT.size]
            del self.buffer[:INPUT_EVENT.size]
            _, _, event_type, code, value = INPUT_EVENT.unpack(raw)
            if event_type == EV_ABS:
                if code in (ABS_X, ABS_MT_POSITION_X):
                    self.x = value
                elif code in (ABS_Y, ABS_MT_POSITION_Y):
                    self.y = value
                elif code == ABS_MT_TRACKING_ID:
                    self.pressed = value != 0xFFFFFFFF
            elif event_type == EV_KEY and code == BTN_TOUCH:
                self.pressed = bool(value)
            elif event_type == EV_SYN and code == SYN_REPORT:
                if self.pressed and not self.was_pressed and self.x is not None and self.y is not None:
                    taps.append((self.x, self.y))
                self.was_pressed = self.pressed
        return taps

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
