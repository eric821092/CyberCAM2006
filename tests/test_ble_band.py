import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "ai-vision" / "driver-dms"))

from ble_band import DANGER, STOP, WARNING, BandAlertPolicy, load_band_settings  # noqa: E402


class BandAlertPolicyTest(unittest.TestCase):
    def test_warning_escalates_repeats_and_stops(self):
        policy = BandAlertPolicy(danger_repeat_sec=3.0)
        self.assertIsNone(policy.update(0.0, "AWAKE", []))
        self.assertEqual(policy.update(1.5, "WARNING", [("closed", 1)]), WARNING)
        self.assertIsNone(policy.update(2.0, "WARNING", []))
        self.assertEqual(policy.update(3.0, "DANGER", [("closed", 2)]), DANGER)
        self.assertIsNone(policy.update(5.0, "DANGER", []))
        self.assertEqual(policy.update(6.0, "DANGER", []), DANGER)
        self.assertIsNone(policy.update(7.0, "DANGER", []))
        self.assertEqual(policy.update(9.1, "DANGER", []), DANGER)
        self.assertEqual(policy.update(9.5, "AWAKE", []), STOP)
        self.assertIsNone(policy.update(10.0, "AWAKE", []))

    def test_no_face_after_warning_stops_band(self):
        policy = BandAlertPolicy()
        policy.update(0.0, "WARNING", [("yawn", 1)])
        self.assertEqual(policy.update(0.5, "NO FACE", []), STOP)

    def test_settings_defaults_and_validation(self):
        settings = load_band_settings(None)
        self.assertTrue(settings.enabled)
        self.assertEqual(settings.name, "CyberCAM-DMS-Band")
        self.assertEqual(load_band_settings({"address": "e8:3d:c1:8c:59:36"}).address, "E8:3D:C1:8C:59:36")
        with self.assertRaises(ValueError):
            load_band_settings({"danger_repeat_sec": 0.2})


if __name__ == "__main__":
    unittest.main()
