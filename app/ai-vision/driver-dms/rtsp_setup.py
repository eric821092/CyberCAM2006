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


def _button(frame: np.ndarray, row: int, label: str, value: str,
            compact_value: bool = False) -> tuple[int, int, int, int]:
    """Draw one setup value row within the centred 80-percent panel."""
    # Eight rows must coexist with the fixed bottom save control on 480px LCDs.
    y1 = 40 + row * 47
    y2 = y1 + 41
    panel_width = int(frame.shape[1] * .80)
    x1 = (frame.shape[1] - panel_width) // 2
    x2 = x1 + panel_width
    cv2.rectangle(frame, (x1, y1), (x2, y2), (40, 40, 40), -1)
    cv2.rectangle(frame, (x1, y1), (x2, y2), (120, 120, 120), 1)
    cv2.putText(frame, label, (x1 + 16, y1 + 29), cv2.FONT_HERSHEY_SIMPLEX,
                .76, (235, 235, 235), 1, cv2.LINE_AA)
    value_x = x1 + (78 if compact_value else 286)
    value_scale = .56 if compact_value else .78
    cv2.putText(frame, value, (value_x, y1 + 29), cv2.FONT_HERSHEY_SIMPLEX,
                value_scale, (120, 255, 120), 1, cv2.LINE_AA)
    return x1, y1, x2, y2


def _save_rect(frame_width: int) -> tuple[int, int, int, int]:
    """Return the visible, right-aligned save button rectangle."""
    panel_width = int(frame_width * .80)
    panel_x = (frame_width - panel_width) // 2
    return panel_x + 255, 423, panel_x + panel_width, 476


def _save_hit_rect(frame_width: int) -> tuple[int, int, int, int]:
    """Return a deliberately larger touch target around the save button."""
    x1, y1, x2, y2 = _save_rect(frame_width)
    return max(0, x1 - 32), max(0, y1 - 12), min(frame_width - 1, x2 + 20), min(479, y2 + 3)


def show_rtsp_setup(display: object, touch: object, settings_path: Path,
                    render: Callable[[np.ndarray], None],
                    orientation_provider: Callable[[], int] | None = None,
                    set_rotation: Callable[[int], None] | None = None,
                    ip_provider: Callable[[], str | None] = local_ip) -> RtspConfig:
    """Show setup before camera/KPU, while keeping display and touch upright."""
    if cv2 is None or np is None:
        raise RuntimeError("RTSP setup UI requires OpenCV and NumPy on CyberCAM")
    config = load_rtsp_config(settings_path)
    choices = {"codec": ("h264", "h265"), "resolution": ((640, 480), (1280, 720), (480, 640)), "fps": (10, 15, 25), "bitrate": (512, 1024, 2048, 4096)}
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
        cv2.putText(frame, "DMS RTSP Server Setup", (64, 30), cv2.FONT_HERSHEY_SIMPLEX,
                    .84, (255, 255, 255), 2, cv2.LINE_AA)
        ip = ip_provider()
        rtsp_url = "rtsp://{}:{}/{}".format(
            ip or "AP-starting", config.port, config.session)
        http_url = "http://{}:8888/{}/".format(
            ip or "AP-starting", config.session)
        rows = [
            ("HTTP Browser", http_url),
            ("RTSP URL", rtsp_url),
            ("Streaming", "ON" if config.enabled else "OFF"),
            ("Codec (web H264)", config.codec.upper()),
            ("Resolution", "{}x{}".format(config.width, config.height)),
            ("FPS", str(config.fps)),
            ("Bitrate", "{} Kbps".format(config.bitrate_kbps)),
            ("Preview", "ON" if config.preview else "OFF"),
        ]
        rects = [_button(frame, index, label, value, compact_value=index < 2)
                 for index, (label, value) in enumerate(rows)]
        save_rect = _save_rect(frame.shape[1])
        cv2.rectangle(frame, save_rect[:2], save_rect[2:], (40, 105, 40), -1)
        cv2.putText(frame, "SAVE & CONTINUE", (save_rect[0] + 15, 457),
                    cv2.FONT_HERSHEY_SIMPLEX, .59, (255, 255, 255), 2,
                    cv2.LINE_AA)
        render(frame)
        for raw_x, raw_y in touch.poll():
            x, y = (touch_to_frame(raw_x, raw_y, orientation)
                    if orientation is not None else (raw_x, raw_y))
            for index, (x1, y1, x2, y2) in enumerate(rects):
                if x1 <= x <= x2 and y1 <= y <= y2:
                    if index == 2: config.enabled = not config.enabled
                    elif index == 3: config.codec = choices["codec"][(choices["codec"].index(config.codec) + 1) % 2]
                    elif index == 4:
                        current = (config.width, config.height); value = choices["resolution"][(choices["resolution"].index(current) + 1) % 3]; config.width, config.height = value
                    elif index == 5: config.fps = choices["fps"][(choices["fps"].index(config.fps) + 1) % 3]
                    elif index == 6: config.bitrate_kbps = choices["bitrate"][(choices["bitrate"].index(config.bitrate_kbps) + 1) % 4]
                    elif index == 7: config.preview = not config.preview
                    break
            else:
                save_x1, save_y1, save_x2, save_y2 = _save_hit_rect(frame.shape[1])
                if save_x1 <= x <= save_x2 and save_y1 <= y <= save_y2:
                    save_rtsp_config(settings_path, config)
                    return config
        time.sleep(.02)
