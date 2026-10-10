"""Hardware independent geometry, calibration and timed DMS alerts."""

from dataclasses import dataclass
from math import ceil
from math import hypot
from statistics import median

# Point order comes from Kendryte k230_sdk face_dense_landmark.cc dict_kp_seq.
LEFT_EYE = (35, 36, 33, 37, 39, 42, 40, 41)
RIGHT_EYE = (89, 90, 87, 91, 93, 96, 94, 95)
OUTER_LIP = (52, 55, 56, 53, 59, 58, 61, 68, 67, 71, 63, 64)
INNER_LIP = (65, 54, 60, 57, 69, 70, 62, 66)


def _distance(points, a, b):
    return hypot(points[a][0] - points[b][0], points[a][1] - points[b][1])


def _ring_ratio(points, ring):
    width = _distance(points, ring[0], ring[4])
    if width < 1:
        return None
    return sum(_distance(points, ring[a], ring[b]) for a, b in ((1, 7), (2, 6), (3, 5))) / (3 * width)


def ratios(points):
    if len(points) != 106:
        raise ValueError("face_landmark must return exactly 106 points")
    left = _ring_ratio(points, LEFT_EYE)
    right = _ring_ratio(points, RIGHT_EYE)
    mouth = _ring_ratio(points, INNER_LIP)
    if left is None or right is None or mouth is None:
        return None
    return (left + right) / 2, mouth


@dataclass
class Settings:
    eye_threshold: float | None = None
    mouth_threshold: float | None = None
    closed_warning_sec: float = 1.5
    closed_critical_sec: float = 3.0
    yawn_warning_sec: float = 1.0
    yawn_critical_sec: float = 2.5
    calibration_samples: int = 25
    alert_volume: int = 73
    camera_idle_sec: float = 180.0
    camera_shutdown_countdown_sec: float = 5.0
    orientation_stable_sec: float = 0.75


class OrientationStabilizer:
    """Apply a new IMU direction only after it remains stable."""

    def __init__(self, initial, stable_seconds=0.75):
        self.current = int(initial) % 4
        self.stable_seconds = max(0.0, float(stable_seconds))
        self.candidate = self.current
        self.candidate_since = None

    def update(self, now, direction):
        direction = int(direction) % 4
        if direction == self.current:
            self.candidate = direction
            self.candidate_since = None
            return None
        if direction != self.candidate:
            self.candidate = direction
            self.candidate_since = now
            return None
        if self.candidate_since is None:
            self.candidate_since = now
            return None
        if now - self.candidate_since < self.stable_seconds:
            return None
        self.current = direction
        self.candidate_since = None
        return direction


class CameraIdleTimer:
    """Track continuous no-face time and return the shutdown countdown."""

    def __init__(self, idle_seconds=180.0, countdown_seconds=5.0):
        self.idle_seconds = max(0.0, float(idle_seconds))
        self.countdown_seconds = max(0.0, float(countdown_seconds))
        self.no_face_since = None

    def reset(self):
        self.no_face_since = None

    def update(self, now, face_detected):
        if face_detected:
            self.reset()
            return None
        if self.no_face_since is None:
            self.no_face_since = now
        elapsed = max(0.0, now - self.no_face_since)
        if elapsed < self.idle_seconds:
            return None
        remaining = self.idle_seconds + self.countdown_seconds - elapsed
        return max(0, int(ceil(remaining)))


class Calibration:
    def __init__(self, settings):
        self.settings = settings
        self.eyes = []
        self.mouths = []
        self.eye_threshold = settings.eye_threshold
        self.mouth_threshold = settings.mouth_threshold

    @property
    def ready(self):
        return self.eye_threshold is not None and self.mouth_threshold is not None

    def add(self, eye, mouth):
        if self.ready:
            return
        if not (0.03 < eye < 0.8 and 0 <= mouth < 0.8):
            return
        self.eyes.append(eye)
        self.mouths.append(mouth)
        if len(self.eyes) >= self.settings.calibration_samples:
            if self.eye_threshold is None:
                self.eye_threshold = median(self.eyes) * 0.65
            if self.mouth_threshold is None:
                self.mouth_threshold = max(0.30, median(self.mouths) * 2.0)


class AlertTracker:
    def __init__(self, settings):
        self.settings = settings
        self.started = {"closed": None, "yawn": None}
        self.level = {"closed": 0, "yawn": 0}

    def reset(self):
        for kind in self.started:
            self.started[kind] = None
            self.level[kind] = 0

    def update(self, now, eye, mouth, calibration):
        if eye is None or mouth is None:
            self.reset()
            return "NO FACE", []
        if not calibration.ready:
            self.reset()
            calibration.add(eye, mouth)
            return "CALIBRATING", []
        active = {"closed": eye < calibration.eye_threshold,
                  "yawn": mouth > calibration.mouth_threshold}
        limits = {"closed": (self.settings.closed_warning_sec, self.settings.closed_critical_sec),
                  "yawn": (self.settings.yawn_warning_sec, self.settings.yawn_critical_sec)}
        events = []
        for kind, is_active in active.items():
            if not is_active:
                self.started[kind] = None
                self.level[kind] = 0
                continue
            if self.started[kind] is None:
                self.started[kind] = now
            elapsed = now - self.started[kind]
            warning, critical = limits[kind]
            level = 2 if elapsed >= critical else 1 if elapsed >= warning else 0
            if level > self.level[kind]:
                events.append((kind, level))
                self.level[kind] = level
        highest = max(self.level.values())
        return ("DANGER" if highest == 2 else "WARNING" if highest == 1 else "AWAKE"), events
