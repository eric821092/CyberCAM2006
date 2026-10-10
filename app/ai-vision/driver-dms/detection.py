"""Recover rotated faces without changing the validated display transforms."""

from types import SimpleNamespace

import cv2
import numpy as np


LANDMARK_NAMES = ("left_eye", "right_eye", "nose", "left_mouth", "right_mouth")


def rotated_input(frame, turns):
    """Rotate upright, then fit into the original KPU input without stretching."""
    height, width = frame.shape[:2]
    rotated = np.ascontiguousarray(np.rot90(frame, turns))
    rh, rw = rotated.shape[:2]
    scale = min(width / rw, height / rh)
    fit_width, fit_height = int(round(rw * scale)), int(round(rh * scale))
    offset_x, offset_y = (width - fit_width) // 2, (height - fit_height) // 2
    canvas = np.empty_like(frame)
    canvas[:] = (104, 117, 123)
    canvas[offset_y:offset_y + fit_height, offset_x:offset_x + fit_width] = (
        cv2.resize(rotated, (fit_width, fit_height))
    )

    def restore(x, y):
        # Pixel centres follow OpenCV resize's half-pixel convention.
        rx = (x - offset_x + 0.5) * rw / fit_width - 0.5
        ry = (y - offset_y + 0.5) * rh / fit_height - 0.5
        if turns % 4 == 1:
            return width - 1 - ry, rx
        if turns % 4 == 2:
            return width - 1 - rx, height - 1 - ry
        if turns % 4 == 3:
            return ry, height - 1 - rx
        return rx, ry

    return canvas, restore


def restore_face(face, restore):
    corners = [restore(x, y) for x in (face.x, face.x + face.w)
               for y in (face.y, face.y + face.h)]
    xs, ys = zip(*corners)
    result = SimpleNamespace(x=min(xs), y=min(ys), w=max(xs) - min(xs),
                             h=max(ys) - min(ys), reliability=face.reliability)
    for name in LANDMARK_NAMES:
        point = getattr(face, name)
        x, y = restore(point.x, point.y)
        setattr(result, name, SimpleNamespace(x=x, y=y))
    return result


class RecoveryFaceDetector:
    """Keep reliable original detections; recover missing or weak rotated faces.

    The IMU controls the display. Recovery estimates face pose, not hinge state.
    Successful recovery stays selected to avoid alternating coordinate paths.
    """

    def __init__(self, detector):
        self.detector = detector
        self.reset()

    def reset(self):
        self.turns = None
        self.misses = 0
        self.next_search = 0.0
        self.candidate_hits = 0

    def _run(self, frame, threshold):
        return [face for face in self.detector.run(
            frame, reliability_threshold=threshold, nms_threshold=0.7)
            if face.w >= 50 and face.h >= 50]

    def _recover(self, frame, turns, threshold):
        canvas, restore = rotated_input(frame, turns)
        faces = self._run(canvas, threshold)
        # A rotated false positive must not change the camera half-turn state.
        faces = [face for face in faces
                 if (face.left_eye.y + face.right_eye.y) / 2
                 < (face.left_mouth.y + face.right_mouth.y) / 2]
        return [restore_face(face, restore) for face in faces]

    def run(self, frame, orientation, now):
        threshold = 0.5 if orientation in (0, 2) else 0.6
        if self.turns is not None:
            faces = self._recover(frame, self.turns, threshold)
            if faces:
                self.misses = 0
                return faces
            self.misses += 1
            if self.misses < 3:
                return []
            self.turns = None
            self.misses = 0
            self.candidate_hits = 0
        faces = self._run(frame, threshold)
        best_score = max((face.reliability for face in faces), default=0.0)
        if (orientation % 2 and best_score >= 0.9) or now < self.next_search:
            return faces
        self.next_search = now + 0.5
        candidates = ((-orientation) % 4,) if orientation % 2 else (2,)
        for turns in candidates:
            recovered = self._recover(frame, turns, threshold)
            recovered_score = max((face.reliability for face in recovered), default=0.0)
            improves = recovered_score >= best_score + 0.1
            # An upside-down face can produce high-confidence but incorrect
            # five points. Compare both horizontal hypotheses without changing
            # the display, and require repeated evidence before switching.
            strong_half_turn = (orientation % 2 == 0 and faces
                                and recovered_score >= 0.9
                                and recovered_score >= best_score + 0.005
                                and 1 - recovered_score <= (1 - best_score) / 2)
            if strong_half_turn:
                self.candidate_hits += 1
            else:
                self.candidate_hits = 0
            if recovered and (not faces or improves
                              or (strong_half_turn and self.candidate_hits >= 3)):
                self.turns = turns
                return recovered
        return faces
