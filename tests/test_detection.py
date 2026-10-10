import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]
                       / "app" / "ai-vision" / "driver-dms"))
from detection import RecoveryFaceDetector, restore_face, rotated_input
from orientation import transform_point


def face():
    result = SimpleNamespace(x=200, y=100, w=120, h=150, reliability=0.95)
    for name, x, y in (("left_eye", 230, 140), ("right_eye", 290, 140),
                       ("nose", 260, 170), ("left_mouth", 240, 210),
                       ("right_mouth", 280, 210)):
        setattr(result, name, SimpleNamespace(x=x, y=y))
    return result


class FakeDetector:
    def __init__(self, results):
        self.results = iter(results)
        self.calls = []

    def run(self, frame, **kwargs):
        self.calls.append((frame, kwargs))
        return next(self.results)


class DetectionTests(unittest.TestCase):
    def test_rotated_input_preserves_aspect_ratio_and_kpu_shape(self):
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        frame[:240, :320] = (10, 20, 30)
        for turns in (1, 2, 3):
            canvas, restore = rotated_input(frame, turns)
            self.assertEqual(canvas.shape, frame.shape)
            self.assertTrue(canvas.flags.c_contiguous)
            # Verify source pixel -> rotated image -> resized canvas -> source.
            x, y = 100.0, 150.0
            rx, ry = transform_point(x, y, (-turns) % 4, 640, 480,
                                     half_turn=(turns == 2))
            scale = 0.75 if turns % 2 else 1.0
            offset_x = 140 if turns % 2 else 0
            cx = (rx + 0.5) * scale - 0.5 + offset_x
            cy = (ry + 0.5) * scale - 0.5
            np.testing.assert_allclose(restore(cx, cy), (x, y))
            if turns % 2:
                np.testing.assert_array_equal(canvas[:, :140],
                    np.full((480, 140, 3), (104, 117, 123), dtype=np.uint8))

    def test_restore_box_and_all_five_points(self):
        original = face()
        _, restore = rotated_input(np.zeros((480, 640, 3), np.uint8), 2)
        mapped = restore_face(original, restore)
        self.assertEqual((mapped.x, mapped.y, mapped.w, mapped.h),
                         (319, 229, 120, 150))
        self.assertEqual((mapped.left_eye.x, mapped.left_eye.y), (409, 339))
        self.assertEqual((mapped.right_mouth.x, mapped.right_mouth.y), (359, 269))
        self.assertEqual(mapped.reliability, original.reliability)

    def test_working_path_is_identical_for_all_four_imu_values(self):
        for orientation in range(4):
            with self.subTest(orientation=orientation):
                frame = np.zeros((480, 640, 3), np.uint8)
                original = face()
                backend = FakeDetector([[original], []])
                detector = RecoveryFaceDetector(backend)
                self.assertEqual(detector.run(frame, orientation, 0), [original])
                self.assertIs(backend.calls[0][0], frame)
                self.assertEqual(len(backend.calls), 2 if orientation % 2 == 0 else 1)
                self.assertEqual(backend.calls[0][1], {
                    "reliability_threshold": 0.6 if orientation % 2 else 0.5,
                    "nms_threshold": 0.7})

    def test_recovery_latches_after_missing_rotated_face(self):
        frame = np.zeros((480, 640, 3), np.uint8)
        for orientation, expected_turns in ((0, 2), (1, 3), (2, 2), (3, 1)):
            with self.subTest(orientation=orientation):
                backend = FakeDetector([[], [face()], [face()]])
                detector = RecoveryFaceDetector(backend)
                self.assertEqual(len(detector.run(frame, orientation, 0)), 1)
                self.assertEqual(detector.turns, expected_turns)
                self.assertEqual(len(detector.run(frame, orientation, 0.1)), 1)
                self.assertEqual(len(backend.calls), 3)
                detector.reset()
                self.assertIsNone(detector.turns)

    def test_no_face_keeps_search_bounded(self):
        frame = np.zeros((480, 640, 3), np.uint8)
        backend = FakeDetector([[], [], [], [], []])
        detector = RecoveryFaceDetector(backend)
        self.assertEqual(detector.run(frame, 1, 0), [])
        self.assertEqual(len(backend.calls), 2)
        self.assertEqual(detector.run(frame, 1, 0.1), [])
        self.assertEqual(len(backend.calls), 3)
        self.assertEqual(detector.run(frame, 1, 0.5), [])
        self.assertEqual(len(backend.calls), 5)

    def test_weak_sideways_detection_only_switches_for_clear_improvement(self):
        frame = np.zeros((480, 640, 3), np.uint8)
        for new_score, switches in ((0.95, True), (0.65, False)):
            with self.subTest(new_score=new_score):
                original, recovered = face(), face()
                original.reliability = 0.62
                recovered.reliability = new_score
                detector = RecoveryFaceDetector(FakeDetector([[original], [recovered]]))
                result = detector.run(frame, 3, 0)
                self.assertEqual(detector.turns, 1 if switches else None)
                if not switches:
                    self.assertIs(result[0], original)

    def test_high_confidence_inverted_face_needs_three_confirmations(self):
        frame = np.zeros((480, 640, 3), np.uint8)
        original, recovered = face(), face()
        original.reliability = 0.991
        recovered.reliability = 0.999
        detector = RecoveryFaceDetector(FakeDetector(
            [[original], [recovered]] * 3))
        for now in (0, 0.5):
            self.assertIs(detector.run(frame, 2, now)[0], original)
            self.assertIsNone(detector.turns)
        result = detector.run(frame, 2, 1.0)
        self.assertEqual(detector.turns, 2)
        self.assertGreater(result[0].left_eye.y, result[0].left_mouth.y)

    def test_recovery_rejects_inverted_five_point_false_positive(self):
        invalid = face()
        invalid.left_eye.y = invalid.right_eye.y = 240
        backend = FakeDetector([[], [invalid]])
        detector = RecoveryFaceDetector(backend)
        self.assertEqual(detector.run(np.zeros((480, 640, 3), np.uint8), 2, 0), [])
        self.assertIsNone(detector.turns)


if __name__ == "__main__":
    unittest.main()
