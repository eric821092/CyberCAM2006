"""Validate open/closed-eye photos with the board's actual KPU models.

Synthetic rotations and mirrors exercise inference geometry, not hinge sensing.
Run on CyberCAM, without a camera app using the KPU at the same time.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np


def fit_frame(image):
    height, width = image.shape[:2]
    scale = min(640 / width, 480 / height)
    w, h = round(width * scale), round(height * scale)
    frame = np.full((480, 640, 3), (104, 117, 123), dtype=np.uint8)
    x, y = (640 - w) // 2, (480 - h) // 2
    frame[y:y+h, x:x+w] = cv2.resize(image, (w, h))
    return frame


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--app-dir", default="/data/app/driver-dms")
    args = parser.parse_args()
    sys.path.insert(0, args.app_dir)
    from walnutpi import kpu
    from detection import RecoveryFaceDetector, rotated_input
    from landmark import FaceLandmark106
    from dms_core import (ratios, Calibration, Settings, AlertTracker,
                          LEFT_EYE, RIGHT_EYE, OUTER_LIP, INNER_LIP)
    from orientation import orient_display_frame, transform_rect

    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    app = Path(args.app_dir)
    detector = kpu.FACE_DETECT(str(app / "face_detection_320.kmodel"),
                               str(app / "prior_data_320.bin"), 320,
                               nncase_version="2.11")
    landmark = FaceLandmark106(app / "face_landmark.kmodel")
    rows, sources = [], []

    def annotate(frame, faces, orientation, filename):
        half_turn = False
        face = max(faces, key=lambda f: f.w * f.h) if faces else None
        if face and orientation % 2 == 0:
            half_turn = (face.left_eye.y + face.right_eye.y
                         > face.left_mouth.y + face.right_mouth.y)
        display = orient_display_frame(frame.copy(), orientation, half_turn)
        result = {"half_turn": bool(half_turn)}
        if face and face.w >= 50 and face.h >= 50:
            x, y, w, h = transform_rect(face.x, face.y, face.w, face.h,
                                        orientation, 640, 480, half_turn)
            points = landmark.run(display, SimpleNamespace(x=x, y=y, w=w, h=h))
            eye, mouth = ratios(points)
            result.update(confidence=float(face.reliability), eye=float(eye),
                          mouth=float(mouth), box=[x, y, w, h],
                          landmarks=points.tolist(), finite=bool(np.isfinite(points).all()))
            cv2.rectangle(display, (x, y), (x+w, y+h), (0, 220, 0), 1)
            for indices in (LEFT_EYE, RIGHT_EYE, OUTER_LIP, INNER_LIP):
                contour = np.rint(points[list(indices)]).astype(np.int32)
                cv2.polylines(display, [contour], True, (0, 220, 0), 1, cv2.LINE_AA)
            text = "Eye {:.3f} Mouth {:.3f} Conf {:.3f}".format(eye, mouth, face.reliability)
        else:
            text = "NO FACE"
        cv2.putText(display, text, (8, 22), cv2.FONT_HERSHEY_SIMPLEX,
                    0.45, (0, 255, 255), 1, cv2.LINE_AA)
        cv2.imwrite(str(output / filename), display)
        result["overlay"] = filename
        return result

    for label, filename in (("normal", "正常.PNG"), ("closed", "閉眼.PNG")):
        source = Path(args.sample_dir) / filename
        image = cv2.imread(str(source))
        if image is None:
            raise ValueError("Cannot read " + str(source))
        sources.append(dict(label=label, filename=filename, shape=list(image.shape),
                            sha256=hashlib.sha256(source.read_bytes()).hexdigest()))
        base = fit_frame(image)
        for mirrored in (False, True):
            reference = np.ascontiguousarray(base[:, ::-1]) if mirrored else base
            for orientation in range(4):
                frame = rotated_input(reference, orientation)[0] if orientation else reference.copy()
                name = "{}_mirror{}_dir{}".format(label, int(mirrored), orientation)
                threshold = 0.6 if orientation % 2 else 0.5
                old = detector.run(frame, reliability_threshold=threshold, nms_threshold=0.7)
                recovery = RecoveryFaceDetector(detector)
                history = []
                for now in (0, 0.5, 1.0, 1.5):
                    found = recovery.run(frame, orientation, now)
                    history.append(dict(time=now, count=len(found), recovery_turns=recovery.turns))
                row = dict(label=label, mirrored=mirrored, orientation=orientation,
                           history=history, recovery_turns=recovery.turns,
                           old=annotate(frame, old, orientation, name+"_old.png"),
                           new=annotate(frame, found, orientation, name+"_new.png"))
                rows.append(row)
                print(json.dumps({k:v for k,v in row.items() if k not in ("old", "new")}), flush=True)

    checks = []
    for mirrored in (False, True):
        for orientation in range(4):
            pair = {r["label"]:r for r in rows
                    if r["mirrored"] == mirrored and r["orientation"] == orientation}
            normal, closed = pair["normal"]["new"], pair["closed"]["new"]
            check = dict(mirrored=mirrored, orientation=orientation)
            if "eye" in normal and "eye" in closed:
                settings = Settings()
                calibration = Calibration(settings)
                for _ in range(settings.calibration_samples):
                    calibration.add(normal["eye"], normal["mouth"])
                tracker = AlertTracker(settings)
                states = []
                for now in (0, 1.5, 3.0):
                    state, _ = tracker.update(now, closed["eye"], closed["mouth"], calibration)
                    states.append(state)
                check.update(normal_eye=normal["eye"], closed_eye=closed["eye"],
                             closed_to_open=closed["eye"]/normal["eye"],
                             eye_threshold=calibration.eye_threshold,
                             closed_detected=closed["eye"] < calibration.eye_threshold,
                             states=states, pass_closed=states[-1] == "DANGER")
            else:
                check["pass_closed"] = False
            checks.append(check)
    result = dict(app_version=(app/"app.txt").read_text(), sources=sources,
                  geometry="four synthetic rotations x two horizontal mirror states",
                  samples=rows, checks=checks)
    (output / "results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print("SUMMARY="+json.dumps(checks), flush=True)


if __name__ == "__main__":
    main()
