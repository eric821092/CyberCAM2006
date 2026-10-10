import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "ai-vision" / "driver-dms"))
from dms_core import (
    AlertTracker,
    Calibration,
    CameraIdleTimer,
    OrientationStabilizer,
    Settings,
    ratios,
)


def sample_points(eye_height=4, mouth_height=2):
    points = [(0.0, 0.0)] * 106

    def ring(indices, x, y, width, height):
        coords = ((x, y), (x + 2, y - height), (x + 5, y - height),
                  (x + 8, y - height), (x + width, y),
                  (x + 8, y + height), (x + 5, y + height), (x + 2, y + height))
        for index, coord in zip(indices, coords):
            points[index] = coord

    ring((35, 36, 33, 37, 39, 42, 40, 41), 10, 10, 10, eye_height)
    ring((89, 90, 87, 91, 93, 96, 94, 95), 30, 10, 10, eye_height)
    ring((65, 54, 60, 57, 69, 70, 62, 66), 20, 30, 12, mouth_height)
    return points


class DmsCoreTests(unittest.TestCase):
    def test_orientation_must_remain_stable_before_change(self):
        stabilizer = OrientationStabilizer(2, stable_seconds=0.75)
        self.assertIsNone(stabilizer.update(0.0, 1))
        self.assertIsNone(stabilizer.update(0.4, 2))
        self.assertIsNone(stabilizer.update(1.0, 1))
        self.assertIsNone(stabilizer.update(1.7, 1))
        self.assertEqual(stabilizer.update(1.75, 1), 1)
        self.assertEqual(stabilizer.current, 1)

    def test_camera_idle_countdown_and_face_reset(self):
        timer = CameraIdleTimer(idle_seconds=180, countdown_seconds=5)
        self.assertIsNone(timer.update(10, False))
        self.assertIsNone(timer.update(189.9, False))
        self.assertEqual(timer.update(190, False), 5)
        self.assertEqual(timer.update(191.2, False), 4)
        self.assertEqual(timer.update(194.1, False), 1)
        self.assertEqual(timer.update(195, False), 0)
        self.assertIsNone(timer.update(195.1, True))
        self.assertIsNone(timer.update(300, False))

    def test_106_point_ratios_track_eye_and_mouth_opening(self):
        open_eye, closed_mouth = ratios(sample_points())
        closed_eye, open_mouth = ratios(sample_points(1, 6))
        self.assertLess(closed_eye, open_eye)
        self.assertGreater(open_mouth, closed_mouth)

    def test_timed_alerts_and_no_face_reset(self):
        settings = Settings(eye_threshold=0.25, mouth_threshold=0.4)
        calibration = Calibration(settings)
        tracker = AlertTracker(settings)
        self.assertEqual(tracker.update(0, 0.1, 0.1, calibration)[0], "AWAKE")
        self.assertEqual(tracker.update(1.5, 0.1, 0.1, calibration),
                         ("WARNING", [("closed", 1)]))
        self.assertEqual(tracker.update(3.0, 0.1, 0.1, calibration),
                         ("DANGER", [("closed", 2)]))
        self.assertEqual(tracker.update(4.0, None, None, calibration), ("NO FACE", []))
        self.assertEqual(tracker.update(4.1, 0.3, 0.1, calibration), ("AWAKE", []))

    def test_yawn_has_its_own_timing(self):
        settings = Settings(eye_threshold=0.25, mouth_threshold=0.4)
        calibration = Calibration(settings)
        tracker = AlertTracker(settings)
        self.assertEqual(tracker.update(0, 0.3, 0.6, calibration), ("AWAKE", []))
        self.assertEqual(tracker.update(1, 0.3, 0.6, calibration),
                         ("WARNING", [("yawn", 1)]))
        self.assertEqual(tracker.update(2.5, 0.3, 0.6, calibration),
                         ("DANGER", [("yawn", 2)]))

    def test_calibration_requires_valid_samples(self):
        settings = Settings(calibration_samples=3)
        calibration = Calibration(settings)
        calibration.add(0, 0)
        self.assertFalse(calibration.ready)
        for _ in range(3):
            calibration.add(0.3, 0.1)
        self.assertTrue(calibration.ready)
        self.assertAlmostEqual(calibration.eye_threshold, 0.195)
        self.assertEqual(calibration.mouth_threshold, 0.30)


if __name__ == "__main__":
    unittest.main()
