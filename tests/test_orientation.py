import sys
import unittest
from pathlib import Path

import numpy as np


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "ai-vision" / "driver-dms"))
from orientation import (
    frame_size,
    orient_display_frame,
    prepare_inference_frame,
    touch_to_frame,
    transform_point,
    transform_rect,
)


def frame_to_touch(x, y, orientation):
    actual = (5 - orientation) % 4
    width, height = frame_size(orientation)
    if actual == 0:
        return x, y
    if actual == 1:
        return height - 1 - y, x
    if actual == 2:
        return width - 1 - x, height - 1 - y
    return y, width - 1 - x


class OrientationTests(unittest.TestCase):
    def test_kpu_input_shape_stays_landscape_in_all_orientations(self):
        frame = np.arange(2 * 3, dtype=np.uint8).reshape((2, 3, 1))
        self.assertIs(prepare_inference_frame(frame, 0), frame)
        self.assertIs(prepare_inference_frame(frame, 1), frame)
        mirrored = prepare_inference_frame(frame, 2)
        self.assertEqual(mirrored.shape, frame.shape)
        np.testing.assert_array_equal(mirrored[:, :, 0], frame[:, ::-1, 0])
        self.assertIs(prepare_inference_frame(frame, 3), frame)

    def test_portrait_display_rotates_annotated_landscape_frame(self):
        frame = np.arange(2 * 3, dtype=np.uint8).reshape((2, 3, 1))
        self.assertIs(orient_display_frame(frame, 0), frame)
        np.testing.assert_array_equal(
            orient_display_frame(frame, 1), np.rot90(frame, k=3))
        self.assertIs(orient_display_frame(frame, 2), frame)
        np.testing.assert_array_equal(
            orient_display_frame(frame, 3), np.rot90(frame, k=1))

    def test_point_and_rect_follow_display_rotation(self):
        self.assertEqual(transform_point(10, 20, 1, 640, 480), (459.0, 10.0))
        self.assertEqual(transform_point(10, 20, 3, 640, 480), (20.0, 629.0))
        self.assertEqual(transform_point(10, 20, 0, 640, 480, True),
                         (629.0, 459.0))
        self.assertEqual(transform_rect(10, 20, 30, 40, 1, 640, 480),
                         (419, 10, 40, 30))

    def test_touch_mapping_round_trips_all_orientations(self):
        for orientation in range(4):
            width, height = frame_size(orientation)
            for point in ((10, 12), (width - 20, 15), (width // 2, height // 2)):
                raw = frame_to_touch(*point, orientation)
                self.assertEqual(touch_to_frame(*raw, orientation), point)


if __name__ == "__main__":
    unittest.main()
