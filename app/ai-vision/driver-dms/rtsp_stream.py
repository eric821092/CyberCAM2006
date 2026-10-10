"""K230 display-writeback (WBC) RTSP streaming with fail-closed diagnostics.

The CyberCAM application is Linux/``walnutpi`` based while the supported WBC
RTSP implementation is provided by the installed K230 multimedia runtime.  Do
not emulate a successful stream: this module only becomes active after that
runtime is present and has started a hardware encoder.
"""

from __future__ import annotations

import importlib
import socket
import time
from dataclasses import dataclass
from typing import Any


@dataclass
class RtspConfig:
    enabled: bool = False
    codec: str = "h265"
    width: int = 640
    height: int = 480
    fps: int = 15
    bitrate_kbps: int = 1024
    preview: bool = True
    port: int = 8554
    session: str = "dms"

    @classmethod
    def from_mapping(cls, value: dict[str, Any] | None) -> "RtspConfig":
        value = value or {}
        codec = str(value.get("codec", "h265")).lower()
        if codec not in ("h264", "h265"):
            codec = "h265"
        width = int(value.get("width", 640))
        height = int(value.get("height", 480))
        if width <= 0 or height <= 0:
            width, height = 640, 480
        return cls(
            enabled=bool(value.get("enabled", False)), codec=codec,
            width=width, height=height, fps=max(1, min(60, int(value.get("fps", 15)))),
            bitrate_kbps=max(100, min(20000, int(value.get("bitrate_kbps", 1024)))),
            preview=bool(value.get("preview", True)),
            port=max(1, min(65535, int(value.get("port", 8554)))),
            session="".join(c for c in str(value.get("session", "dms")) if c.isalnum() or c in "-_")[:32] or "dms",
        )

    def to_mapping(self) -> dict[str, Any]:
        return self.__dict__.copy()


def local_ip() -> str | None:
    """Return the route-selected IPv4 address without sending application data."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("192.0.2.1", 9))
        ip = probe.getsockname()[0]
        return None if ip.startswith("127.") else ip
    except OSError:
        return None
    finally:
        probe.close()


class WbcRtspStreamer:
    """Lifecycle wrapper around the vendor's display writeback encoder.

    WBC captures the final composited display, so it includes every visual DMS
    element.  The vendor worker is separate from the AI loop; its writeback
    pull has a finite timeout and drops unavailable/old frames rather than
    waiting on the application loop.
    """

    def __init__(self, config: RtspConfig):
        self.config = config
        self.running = False
        self.diagnostic = "RTSP disabled" if not config.enabled else "RTSP not started"
        self.url: str | None = None
        self._wbc: Any | None = None

    def start(self) -> bool:
        if not self.config.enabled:
            return False
        try:
            multimedia = importlib.import_module("multimedia")
            wbc_module = importlib.import_module("libs.WBCRtsp")
            wbc = wbc_module.WBCRtsp
            video_type = (multimedia.multi_media_type.media_h265
                          if self.config.codec == "h265"
                          else multimedia.multi_media_type.media_h264)
            # The official WBC implementation owns its worker thread.  It
            # dumps display frames with a finite timeout, so DMS never waits
            # for RTSP client/network back-pressure in its main loop.
            wbc.configure(
                wbc_width=self.config.width,
                wbc_height=self.config.height,
                video_type=video_type,
                bit_rate=self.config.bitrate_kbps,
                gop_len=max(1, self.config.fps),
                enable_audio=False,
            )
            ip = local_ip()
            wbc.start(ip)
            self._wbc = wbc
            self.running = True
            # Current official WBCRtsp hard-codes its server endpoint to
            # port 8554 and session ``test``.  Do not present user-configured
            # values as applied until a vendor API exposes them.
            self.url = "rtsp://{}:8554/test".format(ip or "<wifi-ip>")
            self.diagnostic = "RTSP {} hardware encoder active".format(self.config.codec.upper())
            return True
        except Exception as error:
            self.running = False
            self._wbc = None
            self.diagnostic = "RTSP unavailable: {}: {}".format(type(error).__name__, str(error)[:100])
            return False

    def refresh_network(self) -> None:
        if not self.running:
            return
        ip = local_ip()
        self.url = "rtsp://{}:8554/test".format(ip or "<wifi-disconnected>")
        if ip is None:
            self.diagnostic = "Wi-Fi disconnected; RTSP will be reachable after reconnect"

    def stop(self) -> None:
        if self._wbc is not None:
            try:
                self._wbc.stop()
            except Exception as error:
                self.diagnostic = "RTSP stop warning: {}".format(type(error).__name__)
        self._wbc = None
        self.running = False
