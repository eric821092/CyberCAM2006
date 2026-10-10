import importlib.util
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).resolve().parents[1] / "app" / "ai-vision" / "driver-dms"
sys.path.insert(0, str(APP))

from rtsp_stream import RtspConfig, WbcRtspStreamer
from rtsp_setup import load_rtsp_config, save_rtsp_config
import rtsp_stream


class RtspConfigTest(unittest.TestCase):
    def test_invalid_values_are_constrained(self):
        config = RtspConfig.from_mapping({"codec": "vp9", "width": -1, "height": 0,
                                          "fps": 100, "bitrate_kbps": 9,
                                          "port": 70000, "session": "../bad url"})
        self.assertEqual("h265", config.codec)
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

    def test_missing_vendor_runtime_fails_closed(self):
        stream = WbcRtspStreamer(RtspConfig(enabled=True))
        with patch.object(rtsp_stream.importlib, "import_module", side_effect=ModuleNotFoundError("multimedia")):
            self.assertFalse(stream.start())
        self.assertFalse(stream.running)
        self.assertIn("RTSP unavailable", stream.diagnostic)

    def test_vendor_wbc_uses_h264_when_selected(self):
        calls = []
        class FakeWbc:
            @classmethod
            def configure(cls, **kwargs): calls.append(("configure", kwargs))
            @classmethod
            def start(cls, ip): calls.append(("start", ip))
            @classmethod
            def stop(cls): calls.append(("stop",))
        multimedia = types.SimpleNamespace(
            multi_media_type=types.SimpleNamespace(media_h264="264", media_h265="265"))
        modules = {"multimedia": multimedia, "libs.WBCRtsp": types.SimpleNamespace(WBCRtsp=FakeWbc)}
        stream = WbcRtspStreamer(RtspConfig(enabled=True, codec="h264", bitrate_kbps=2048))
        with patch.object(rtsp_stream.importlib, "import_module", side_effect=lambda name: modules[name]), patch.object(rtsp_stream, "local_ip", return_value="192.168.1.8"):
            self.assertTrue(stream.start())
        self.assertEqual("264", calls[0][1]["video_type"])
        self.assertEqual(2048, calls[0][1]["bit_rate"])
        self.assertEqual("rtsp://192.168.1.8:8554/test", stream.url)


if __name__ == "__main__":
    unittest.main()
