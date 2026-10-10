"""Touch-only RTSP setup shown before DMS claims camera or AI resources."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Callable

try:
    import cv2
    import numpy as np
except ImportError:  # Enables configuration-data tests on development hosts.
    cv2 = None
    np = None

from rtsp_stream import RtspConfig, local_ip
from orientation import touch_to_frame


def load_rtsp_config(settings_path: Path) -> RtspConfig:
    try:
        with settings_path.open(encoding="utf-8") as source:
            return RtspConfig.from_mapping(json.load(source).get("rtsp"))
    except (OSError, ValueError, TypeError):
        return RtspConfig()


def save_rtsp_config(settings_path: Path, config: RtspConfig) -> None:
    with settings_path.open(encoding="utf-8") as source:
        values = json.load(source)
    values["rtsp"] = config.to_mapping()
    temporary = settings_path.with_suffix(".json.tmp")
    with temporary.open("w", encoding="utf-8") as target:
        json.dump(values, target, ensure_ascii=False, indent=2)
        target.write("\n")
    os.replace(temporary, settings_path)


def _button(frame: np.ndarray, row: int, label: str, value: str) -> tuple[int, int, int, int]:
    y1 = 42 + row * 57
    y2 = y1 + 47
    x1, x2 = 18, frame.shape[1] - 18
    cv2.rectangle(frame, (x1, y1), (x2, y2), (40, 40, 40), -1)
    cv2.rectangle(frame, (x1, y1), (x2, y2), (120, 120, 120), 1)
    cv2.putText(frame, label, (x1 + 12, y1 + 30), cv2.FONT_HERSHEY_SIMPLEX, .52, (235, 235, 235), 1, cv2.LINE_AA)
    cv2.putText(frame, value, (x1 + 215, y1 + 30), cv2.FONT_HERSHEY_SIMPLEX, .52, (120, 255, 120), 1, cv2.LINE_AA)
    return x1, y1, x2, y2


def show_rtsp_setup(display: object, touch: object, settings_path: Path,
                    render: Callable[[np.ndarray], None],
                    orientation_provider: Callable[[], int] | None = None,
                    set_rotation: Callable[[int], None] | None = None) -> RtspConfig:
    """Show setup before camera/KPU, while keeping display and touch upright."""
    if cv2 is None or np is None:
        raise RuntimeError("RTSP setup UI requires OpenCV and NumPy on CyberCAM")
    config = load_rtsp_config(settings_path)
    choices = {"codec": ("h265", "h264"), "resolution": ((640, 480), (1280, 720), (480, 640)), "fps": (10, 15, 25), "bitrate": (512, 1024, 2048, 4096)}
    orientation = None
    next_orientation_check = 0.0
    while True:
        now = time.monotonic()
        if orientation_provider is not None and now >= next_orientation_check:
            detected = int(orientation_provider()) % 4
            if detected != orientation:
                orientation = detected
                if set_rotation is not None:
                    set_rotation(orientation)
            next_orientation_check = now + .25
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        cv2.putText(frame, "DMS RTSP Server Setup", (18, 27), cv2.FONT_HERSHEY_SIMPLEX, .72, (255, 255, 255), 2, cv2.LINE_AA)
        rows = [
            ("Streaming", "ON" if config.enabled else "OFF"),
            ("Codec", config.codec.upper()),
            ("Resolution", "{}x{}".format(config.width, config.height)),
            ("FPS", str(config.fps)),
            ("Bitrate", "{} Kbps".format(config.bitrate_kbps)),
            ("Preview", "ON" if config.preview else "OFF"),
        ]
        rects = [_button(frame, index, label, value) for index, (label, value) in enumerate(rows)]
        ip = local_ip()
        url = "RTSP URL: rtsp://{}:{}/{}".format(
            ip or "Wi-Fi disconnected", config.port, config.session)
        cv2.putText(frame, "Wi-Fi: {}".format(ip or "not connected"), (22, 400), cv2.FONT_HERSHEY_SIMPLEX, .43, (150, 180, 255), 1, cv2.LINE_AA)
        cv2.putText(frame, url, (22, 421), cv2.FONT_HERSHEY_SIMPLEX, .40, (150, 255, 150), 1, cv2.LINE_AA)
        cv2.rectangle(frame, (18, 435), (622, 475), (40, 105, 40), -1)
        cv2.putText(frame, "SAVE & CONTINUE", (205, 461), cv2.FONT_HERSHEY_SIMPLEX, .62, (255, 255, 255), 2, cv2.LINE_AA)
        render(frame)
        for raw_x, raw_y in touch.poll():
            x, y = (touch_to_frame(raw_x, raw_y, orientation)
                    if orientation is not None else (raw_x, raw_y))
            for index, (x1, y1, x2, y2) in enumerate(rects):
                if x1 <= x <= x2 and y1 <= y <= y2:
                    if index == 0: config.enabled = not config.enabled
                    elif index == 1: config.codec = choices["codec"][(choices["codec"].index(config.codec) + 1) % 2]
                    elif index == 2:
                        current = (config.width, config.height); value = choices["resolution"][(choices["resolution"].index(current) + 1) % 3]; config.width, config.height = value
                    elif index == 3: config.fps = choices["fps"][(choices["fps"].index(config.fps) + 1) % 3]
                    elif index == 4: config.bitrate_kbps = choices["bitrate"][(choices["bitrate"].index(config.bitrate_kbps) + 1) % 4]
                    elif index == 5: config.preview = not config.preview
                    break
            else:
                if 18 <= x <= 622 and 435 <= y <= 475:
                    save_rtsp_config(settings_path, config)
                    return config
        time.sleep(.02)
