"""Linux FFmpeg/V4L2 RTSP publisher for the final rendered DMS frame."""
from __future__ import annotations
import ipaddress
import os
import socket
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

APP_DIR = Path(__file__).resolve().parent
MEDIAMTX = APP_DIR / "bin" / "mediamtx"
MEDIAMTX_CONFIG = APP_DIR / "rtsp" / "mediamtx.yml"

@dataclass
class RtspConfig:
    enabled: bool = False
    # H.264 is the browser-compatible baseline for the built-in HLS player.
    codec: str = "h264"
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
        codec = str(value.get("codec", "h264")).lower()
        codec = codec if codec in ("h264", "h265") else "h264"
        width, height = int(value.get("width", 640)), int(value.get("height", 480))
        if width <= 0 or height <= 0 or width % 2 or height % 2:
            width, height = 640, 480
        return cls(enabled=bool(value.get("enabled", False)), codec=codec, width=width, height=height,
                   fps=max(1, min(60, int(value.get("fps", 15)))),
                   bitrate_kbps=max(100, min(20000, int(value.get("bitrate_kbps", 1024)))),
                   preview=bool(value.get("preview", True)),
                   port=max(1, min(65535, int(value.get("port", 8554)))),
                   session="".join(c for c in str(value.get("session", "dms")) if c.isalnum() or c in "-_")[:32] or "dms")

    def to_mapping(self) -> dict[str, Any]:
        return self.__dict__.copy()

def local_ip() -> str | None:
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("192.0.2.1", 9))
        value = probe.getsockname()[0]
        return None if value.startswith("127.") else value
    except OSError:
        return None
    finally:
        probe.close()

class RtspStreamer:
    """Background publisher with a one-frame latest-wins queue.

    offer() only replaces a pending frame. Pipe writes and network backpressure
    remain in _send_loop, keeping the DMS AI/render loop non-blocking.
    """
    def __init__(self, config: RtspConfig, ip_provider: Any = local_ip):
        self.config, self.running = config, False
        self._ip_provider = ip_provider
        self.diagnostic = "RTSP disabled" if not config.enabled else "RTSP not started"
        self.url: str | None = None
        self.dropped_frames = 0
        self.display_orientation: int | None = None
        self.source_size: tuple[int, int] | None = None
        self._latest: Any | None = None
        self._lock, self._ready, self._stop = threading.Lock(), threading.Event(), threading.Event()
        self._worker: threading.Thread | None = None
        self._publisher: subprocess.Popen[bytes] | None = None
        self._server: subprocess.Popen[bytes] | None = None

    def _publisher_url(self) -> str:
        return "rtsp://{}:{}/{}".format(self._ip_provider() or "127.0.0.1", self.config.port, self.config.session)

    def _reader_url(self) -> str:
        return "rtsp://{}:{}/{}".format(self._ip_provider() or "<ap-unavailable>", self.config.port, self.config.session)

    @property
    def http_url(self) -> str:
        """Return the MediaMTX browser player URL served from the local AP."""
        return "http://{}:8888/{}/".format(
            self._ip_provider() or "<ap-unavailable>", self.config.session)

    def _write_mediamtx_config(self) -> bool:
        """Bind RTSP and HLS only to the active K230 AP IPv4 address."""
        host = self._ip_provider()
        try:
            host = str(ipaddress.IPv4Address(host or ""))
        except ipaddress.AddressValueError:
            self.diagnostic = "K230 AP has no valid IPv4 address"
            return False
        content = "\n".join((
            "logLevel: info",
            "rtsp: yes",
            "rtmp: no",
            "rtspTransports: [tcp]",
            "rtspAddress: {}:{}".format(host, self.config.port),
            "hls: yes",
            "hlsAddress: {}:8888".format(host),
            # MPEG-TS avoids fMP4/low-latency MSE incompatibilities on phones.
            "hlsVariant: mpegts",
            "hlsAlwaysRemux: yes",
            "webrtc: no",
            "srt: no",
            "api: no",
            "metrics: no",
            "pprof: no",
            "pathDefaults:",
            "  source: publisher",
            "paths:",
            "  {}: {{}}".format(self.config.session),
            "",
        ))
        try:
            MEDIAMTX_CONFIG.parent.mkdir(parents=True, exist_ok=True)
            temporary = MEDIAMTX_CONFIG.with_suffix(".yml.tmp")
            temporary.write_text(content, encoding="utf-8")
            os.replace(temporary, MEDIAMTX_CONFIG)
            return True
        except OSError:
            self.diagnostic = "RTSP server configuration write failed"
            return False

    def _server_reachable(self) -> bool:
        host = self._ip_provider() or "127.0.0.1"
        try:
            with socket.create_connection((host, self.config.port), timeout=.3):
                return True
        except OSError:
            return False

    def _start_server_if_needed(self) -> bool:
        if self._server_reachable():
            return True
        if not MEDIAMTX.is_file():
            self.diagnostic = "RTSP server unavailable: install MediaMTX first"
            return False
        if not self._write_mediamtx_config():
            return False
        try:
            self._server = subprocess.Popen([str(MEDIAMTX), str(MEDIAMTX_CONFIG)], stdin=subprocess.DEVNULL,
                                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            for _ in range(10):
                if self._server_reachable():
                    return True
                self._stop.wait(.2)
        except OSError as error:
            self.diagnostic = "RTSP server start failed: {}".format(type(error).__name__)
            return False
        self.diagnostic = "RTSP server did not listen on port {}".format(self.config.port)
        return False

    def start(self) -> bool:
        if not self.config.enabled or not self._start_server_if_needed():
            return False
        encoder = "hevc_v4l2m2m" if self.config.codec == "h265" else "h264_v4l2m2m"
        command = ["ffmpeg", "-hide_banner", "-loglevel", "warning", "-nostdin", "-f", "rawvideo",
                   "-pixel_format", "bgr24", "-video_size", "{}x{}".format(self.config.width, self.config.height),
                   "-framerate", str(self.config.fps), "-i", "pipe:0", "-pix_fmt", "yuv420p", "-c:v", encoder,
                   "-b:v", "{}k".format(self.config.bitrate_kbps), "-g", str(self.config.fps), "-f", "rtsp",
                   "-rtsp_transport", "tcp", self._publisher_url()]
        try:
            self._publisher = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                                stderr=subprocess.PIPE, start_new_session=True)
        except OSError as error:
            self.diagnostic = "RTSP encoder start failed: {}".format(type(error).__name__)
            return False
        # V4L2 can reject an unsupported codec option immediately after Popen.
        # Do not wait on _stop here: it might still be set from a previous run.
        time.sleep(.15)
        if self._publisher.poll() is not None:
            self.diagnostic = "RTSP encoder stopped: {}".format(self._process_error(self._publisher))
            self._publisher = None
            return False
        self._stop.clear()
        self._worker = threading.Thread(target=self._send_loop, name="dms-rtsp", daemon=True)
        self._worker.start()
        self.running, self.url = True, self._reader_url()
        self.diagnostic = "RTSP {} hardware encoder active".format(self.config.codec.upper())
        return True

    def offer(self, frame: Any) -> None:
        if not self.running or self._stop.is_set() or frame is None:
            return
        if getattr(frame, "shape", None) is None or len(frame.shape) != 3 or frame.shape[2] != 3:
            self.diagnostic = "RTSP skipped: invalid display frame"
            return
        with self._lock:
            if self._latest is not None:
                self.dropped_frames += 1
            self._latest = frame.copy()
        self._ready.set()

    def update_display_geometry(self, width: int, height: int, orientation: int) -> None:
        """Record a stable display rotation without restarting the encoder."""
        self.source_size = (int(width), int(height))
        self.display_orientation = int(orientation) % 4

    def _fit_frame(self, frame: Any) -> Any:
        """Letterbox a rotated display into the configured encoder geometry."""
        # Keep configuration and queue tests runnable on host machines that
        # intentionally do not install the board's OpenCV/NumPy stack.
        import cv2
        import numpy as np
        source_height, source_width = frame.shape[:2]
        target_width, target_height = self.config.width, self.config.height
        if (source_width, source_height) == (target_width, target_height):
            return frame
        scale = min(target_width / source_width, target_height / source_height)
        resized_width = max(2, int(round(source_width * scale)) // 2 * 2)
        resized_height = max(2, int(round(source_height * scale)) // 2 * 2)
        resized = cv2.resize(frame, (resized_width, resized_height),
                             interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
        fitted = np.zeros((target_height, target_width, 3), dtype=np.uint8)
        x = (target_width - resized_width) // 2
        y = (target_height - resized_height) // 2
        fitted[y:y + resized_height, x:x + resized_width] = resized
        return fitted

    def _send_loop(self) -> None:
        while not self._stop.is_set():
            self._ready.wait(.25)
            self._ready.clear()
            with self._lock:
                frame, self._latest = self._latest, None
            if frame is None:
                continue
            frame = self._fit_frame(frame)
            process = self._publisher
            if process is None or process.poll() is not None or process.stdin is None:
                self.running = False
                self.diagnostic = "RTSP encoder stopped: {}".format(self._process_error(process))
                return
            try:
                # NumPy's multidimensional memoryview is not accepted by
                # this board's CPython buffered pipe; this conversion runs
                # only in the worker, never on the DMS render thread.
                process.stdin.write(frame.tobytes())
                process.stdin.flush()
            except (BrokenPipeError, OSError, ValueError):
                self.running, self.diagnostic = False, "RTSP publish interrupted; Wi-Fi/server reconnect required"
                return

    @staticmethod
    def _process_error(process: subprocess.Popen[bytes] | None) -> str:
        if process is None or process.stderr is None:
            return "unknown error"
        try:
            detail = process.stderr.read(240).decode("utf-8", "replace").replace("\n", " ").strip()
            return detail[:180] or "no stderr output"
        except OSError:
            return "stderr unavailable"

    def refresh_network(self) -> None:
        self.url = self._reader_url()
        if self.running and self._ip_provider() is None:
            self.diagnostic = "K230 AP unavailable; RTSP will recover after reconnect"

    def stop(self) -> None:
        self._stop.set(); self._ready.set()
        if self._worker is not None:
            self._worker.join(timeout=1.0)
        for process in (self._publisher, self._server):
            if process is not None and process.poll() is None:
                process.terminate()
        self._publisher = self._server = self._worker = None
        self.running = False

WbcRtspStreamer = RtspStreamer
