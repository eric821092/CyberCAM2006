"""Run manually on CyberCAM: python3 board_detection_replay.py IMAGE --app-dir DIR.

IMAGE is an upright 640x480 reference. Synthetic rotations test recovery and
coordinate mapping; they do not replace the eight physical-pose regressions.
"""

import argparse
import json
import sys
from types import SimpleNamespace

import cv2
import numpy as np


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image")
    parser.add_argument("--app-dir", default="/data/app/driver-dms")
    args = parser.parse_args()
    sys.path.insert(0, args.app_dir)
    from walnutpi import kpu
    from detection import RecoveryFaceDetector, rotated_input
    from landmark import FaceLandmark106
    from dms_core import ratios
    from orientation import orient_display_frame, transform_rect

    detector = kpu.FACE_DETECT(args.app_dir + "/face_detection_320.kmodel",
                               args.app_dir + "/prior_data_320.bin", 320,
                               nncase_version="2.11")
    landmark = FaceLandmark106(args.app_dir + "/face_landmark.kmodel")
    base = cv2.imread(args.image)
    if base is None or base.shape != (480, 640, 3):
        raise ValueError("Expected an upright 640x480 BGR reference image")
    results = []
    for orientation in range(4):
        frame = rotated_input(base, orientation)[0] if orientation else base.copy()
        threshold = 0.6 if orientation % 2 else 0.5
        old = detector.run(frame, reliability_threshold=threshold, nms_threshold=0.7)
        recovery = RecoveryFaceDetector(detector)
        # Allow three spaced checks for a high-confidence inverted hypothesis.
        for now in (0, 0.5, 1.0):
            found = recovery.run(frame, orientation, now)
        row = dict(orientation=orientation, input_shape=list(frame.shape),
                   legacy_count=len(old), recovered_count=len(found),
                   legacy_scores=[face.reliability for face in old],
                   recovery_turns=recovery.turns,
                   boxes=[[f.x, f.y, f.w, f.h, f.reliability] for f in found])
        if found:
            face = max(found, key=lambda f: f.w * f.h)
            half_turn = orientation % 2 == 0 and (
                face.left_eye.y + face.right_eye.y
                > face.left_mouth.y + face.right_mouth.y)
            display = orient_display_frame(frame, orientation, half_turn)
            x, y, w, h = transform_rect(face.x, face.y, face.w, face.h,
                                        orientation, 640, 480, half_turn)
            points = landmark.run(display, SimpleNamespace(x=x, y=y, w=w, h=h))
            row["landmark_shape"] = list(points.shape)
            row["landmark_finite"] = bool(np.isfinite(points).all())
            row["eye_mouth"] = [float(value) for value in ratios(points)]
        results.append(row)
    print("VALIDATION_JSON=" + json.dumps(results))
    if not all(row["recovered_count"] and row.get("landmark_finite") for row in results):
        raise SystemExit("Replay failed: missing face or invalid landmarks")


if __name__ == "__main__":
    main()
