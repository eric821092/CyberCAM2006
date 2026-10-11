import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np

APP = Path(__file__).resolve().parents[1] / "app" / "ai-vision" / "driver-dms"
sys.path.insert(0, str(APP))

from rtsp_stream import RtspConfig, RtspStreamer
from rtsp_setup import load_rtsp_config, save_rtsp_config
from k230_hotspot import HotspotError, K230Hotspot
import rtsp_stream


class RtspConfigTest(unittest.TestCase):
    def test_invalid_values_are_constrained(self):
        config = RtspConfig.from_mapping({"codec": "vp9", "width": -1, "height": 0,
                                          "fps": 100, "bitrate_kbps": 9,
                                          "port": 70000, "session": "../bad url"})
        self.assertEqual("h264", config.codec)
        self.assertEqual((640, 480), (config.width, config.height))
        self.assertEqual(60, config.fps)
        self.assertEqual(100, config.bitrate_kbps)
        self.assertEqual(65535, config.port)
        self.assertEqual("badurl", config.session)

    def test_save_preserves_dms_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            path.write_text(json.dumps({"alert_volume": 73}), encoding="utf-8")
            save_rtsp_config(path, RtspConfig(enabled=True, codec="h264"))
            persisted = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(73, persisted["alert_volume"])
            self.assertTrue(persisted["rtsp"]["enabled"])
            self.assertEqual("h264", load_rtsp_config(path).codec)

    def test_missing_server_fails_closed(self):
        stream = RtspStreamer(RtspConfig(enabled=True))
        with patch.object(rtsp_stream, "MEDIAMTX", Path("missing-mediamtx")), patch.object(rtsp_stream, "MEDIAMTX_CONFIG", Path("missing-config")):
            self.assertFalse(stream.start())
        self.assertFalse(stream.running)
        self.assertIn("server unavailable", stream.diagnostic)

    def test_h264_uses_hardware_encoder_and_latest_frame_queue(self):
        process = MagicMock()
        process.poll.return_value = None
        process.stdin = MagicMock()
        stream = RtspStreamer(RtspConfig(enabled=True, codec="h264", bitrate_kbps=2048), ip_provider=lambda: "192.168.4.1")
        with patch.object(stream, "_start_server_if_needed", return_value=True), patch.object(rtsp_stream.subprocess, "Popen", return_value=process) as popen:
            self.assertTrue(stream.start())
            self.assertIn("h264_v4l2m2m", popen.call_args.args[0])
            self.assertIn("2048k", popen.call_args.args[0])
            self.assertEqual("rtsp://192.168.4.1:8554/dms", stream.url)
            stream.stop()

    def test_hotspot_rejects_missing_or_short_password(self):
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaises(HotspotError):
                K230Hotspot().start()

    def test_hotspot_uses_k230_ap_and_returns_its_address(self):
        hotspot_command = MagicMock(returncode=0, stdout="", stderr="")
        address_command = MagicMock(returncode=0, stdout="10.42.0.1/24\n", stderr="")
        with patch("k230_hotspot.subprocess.run", side_effect=[hotspot_command, address_command]):
            hotspot = K230Hotspot(ssid="CyberCAM-Test", password="safe-test-pass")
            self.assertEqual("10.42.0.1", hotspot.start())

    @unittest.skipUnless(importlib.util.find_spec("cv2"), "requires board OpenCV")
    def test_portrait_display_is_letterboxed_without_reencoding_geometry_change(self):
        stream = RtspStreamer(RtspConfig(enabled=True, width=640, height=480))
        portrait = np.full((640, 480, 3), 70, dtype=np.uint8)
        fitted = stream._fit_frame(portrait)
        self.assertEqual((480, 640, 3), fitted.shape)
        self.assertTrue(np.all(fitted[:, 0] == 0))
        self.assertTrue(np.all(fitted[:, 140] == 70))


if __name__ == "__main__":
    unittest.main()
