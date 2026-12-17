"""Standalone CyberCAM driver monitoring app."""

import json
import faulthandler
import os
import time
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
from walnutpi import Display, Sensor, kpu, direction

from audio_alert import SynthAlert
from ble_band import BandAlertPolicy, BleBand, load_band_settings
from detection import RecoveryFaceDetector
from dms_core import (
    AlertTracker,
    Calibration,
    CameraIdleTimer,
    INNER_LIP,
    LEFT_EYE,
    OUTER_LIP,
    OrientationStabilizer,
    RIGHT_EYE,
    Settings,
    ratios,
)
from landmark import FaceLandmark106
from k230_hotspot import HotspotError, K230Hotspot
from orientation import (
    orient_display_frame,
    prepare_inference_frame,
    touch_to_frame,
    transform_rect,
)
from rtsp_setup import show_rtsp_setup
from rtsp_stream import RtspStreamer
from touch_input import TouchInput

HERE = Path(__file__).resolve().parent
SCREENSHOT_REQUEST = Path("/tmp/driver-dms-capture")
SCREENSHOT_PATH = Path("/tmp/driver-dms-screen.png")
TEMPERATURE_PATH = Path("/sys/class/thermal/thermal_zone0/temp")
faulthandler.enable(all_threads=True)


def _load_settings():
    with (HERE / "settings.json").open(encoding="utf-8") as f:
        values = json.load(f)
    values.pop("rtsp", None)
    values.pop("ble_band", None)
    return Settings(**values)


def _load_band_settings():
    with (HERE / "settings.json").open(encoding="utf-8") as f:
        return load_band_settings(json.load(f).get("ble_band"))


def _state_color(state):
    return {
        "AWAKE": (0, 220, 0),
        "WARNING": (0, 255, 255),
        "DANGER": (0, 0, 255),
        "CALIBRATING": (255, 255, 255),
        "CAMERA OFF": (255, 180, 80),
    }.get(state, (160, 160, 160))


def _draw_face_landmarks(frame, points, state):
    if points is None:
        return
    color = _state_color(state)
    for indices in (LEFT_EYE, RIGHT_EYE, OUTER_LIP, INNER_LIP):
        contour = np.asarray(
            [[int(round(points[index][0])), int(round(points[index][1]))]
             for index in indices],
            dtype=np.int32,
        ).reshape((-1, 1, 2))
        cv2.polylines(frame, [contour], True, color, 2, cv2.LINE_AA)
        for x, y in contour.reshape((-1, 2)):
            cv2.circle(frame, (int(x), int(y)), 3, color, -1, cv2.LINE_AA)


def _face_is_upside_down(face):
    """Use RetinaFace's five points to distinguish states 3/7 from 1/5."""
    eye_y = (face.left_eye.y + face.right_eye.y) / 2.0
    mouth_y = (face.left_mouth.y + face.right_mouth.y) / 2.0
    return eye_y > mouth_y


def _draw(frame, state, eye, mouth, calibration, fps, message):
    color = _state_color(state)
    cv2.rectangle(frame, (0, 0), (frame.shape[1], 78), (24, 24, 24), -1)
    cv2.putText(frame, "DMS  " + state, (12, 33), cv2.FONT_HERSHEY_SIMPLEX,
                0.8, color, 2, cv2.LINE_AA)
    font_path = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
    if hasattr(cv2, "freetype") and os.path.exists(font_path):
        if not hasattr(_draw, "font"):
            _draw.font = cv2.freetype.createFreeType2()
            _draw.font.loadFontData(font_path, 0)
        zh = {"NO FACE": "未偵測到人臉，暫停監測",
              "CALIBRATING": "請睜眼、閉嘴並面向鏡頭",
              "AWAKE": "正常監測中", "WARNING": "請留意疲勞",
              "DANGER": "請安全停車休息",
              "CAMERA OFF": "相機已關閉，點擊相機按鈕開啟"}[state]
        _draw.font.putText(frame, zh, (12, 65), 21, (240, 240, 240),
                           -1, cv2.LINE_AA, True)
    else:
        cv2.putText(frame, message, (12, 62), cv2.FONT_HERSHEY_SIMPLEX,
                    0.48, (240, 240, 240), 1, cv2.LINE_AA)
    detail = "Eye {} / {}  Mouth {} / {}  FPS {:.1f}".format(
        "-" if eye is None else "{:.3f}".format(eye),
        "-" if calibration.eye_threshold is None else "{:.3f}".format(calibration.eye_threshold),
        "-" if mouth is None else "{:.3f}".format(mouth),
        "-" if calibration.mouth_threshold is None else "{:.3f}".format(calibration.mouth_threshold),
        fps)
    cv2.rectangle(frame, (0, frame.shape[0] - 28),
                  (frame.shape[1], frame.shape[0]), (24, 24, 24), -1)
    cv2.putText(frame, detail, (9, frame.shape[0] - 9),
                cv2.FONT_HERSHEY_SIMPLEX, 0.42, (230, 230, 230), 1, cv2.LINE_AA)


def _mute_button_rect(frame):
    height = max(50, min(58, frame.shape[0] // 8))
    width = max(84, min(96, frame.shape[1] // 5))
    margin = 10
    return (frame.shape[1] - margin - width, margin,
            frame.shape[1] - margin, margin + height)


def _camera_button_rect(frame):
    mute_x1, y1, _, y2 = _mute_button_rect(frame)
    width = max(84, min(96, frame.shape[1] // 5))
    gap = 14
    return (mute_x1 - gap - width, y1, mute_x1 - gap, y2)


def _mute_hit_rect(frame):
    """Use a larger target than the visible button for in-car operation."""
    x1, y1, x2, y2 = _mute_button_rect(frame)
    camera_x2 = _camera_button_rect(frame)[2]
    boundary = (camera_x2 + x1) // 2
    return (boundary + 1, max(0, y1 - 12),
            min(frame.shape[1] - 1, x2 + 12),
            min(frame.shape[0] - 1, y2 + 12))


def _camera_hit_rect(frame):
    x1, y1, x2, y2 = _camera_button_rect(frame)
    mute_x1 = _mute_button_rect(frame)[0]
    boundary = (x2 + mute_x1) // 2
    return (max(0, x1 - 12), max(0, y1 - 12), boundary,
            min(frame.shape[0] - 1, y2 + 12))


def _draw_mute_button(frame, muted):
    x1, y1, x2, y2 = _mute_button_rect(frame)
    fill = (48, 48, 48) if not muted else (48, 32, 72)
    border = (230, 230, 230) if not muted else (80, 80, 255)
    cv2.rectangle(frame, (x1, y1), (x2, y2), fill, -1)
    cv2.rectangle(frame, (x1, y1), (x2, y2), border, 2)
    cy = (y1 + y2) // 2
    center_x = (x1 + x2) // 2
    speaker_x = center_x - 18
    cv2.rectangle(frame, (speaker_x, cy - 7), (speaker_x + 7, cy + 7),
                  (245, 245, 245), -1)
    cone = np.asarray(((speaker_x + 7, cy - 7), (speaker_x + 17, cy - 15),
                       (speaker_x + 17, cy + 15), (speaker_x + 7, cy + 7)),
                      dtype=np.int32)
    cv2.fillConvexPoly(frame, cone, (245, 245, 245))
    if muted:
        cv2.line(frame, (center_x + 8, cy - 10), (center_x + 23, cy + 10), border, 3, cv2.LINE_AA)
        cv2.line(frame, (center_x + 23, cy - 10), (center_x + 8, cy + 10), border, 3, cv2.LINE_AA)
    else:
        cv2.ellipse(frame, (speaker_x + 17, cy), (10, 13), 0, -55, 55,
                    (120, 255, 120), 2, cv2.LINE_AA)
        cv2.ellipse(frame, (speaker_x + 17, cy), (18, 20), 0, -50, 50,
                    (120, 255, 120), 2, cv2.LINE_AA)


def _draw_camera_button(frame, camera_on):
    x1, y1, x2, y2 = _camera_button_rect(frame)
    fill = (40, 58, 40) if camera_on else (48, 32, 72)
    border = (120, 255, 120) if camera_on else (80, 80, 255)
    cv2.rectangle(frame, (x1, y1), (x2, y2), fill, -1)
    cv2.rectangle(frame, (x1, y1), (x2, y2), border, 2)
    cx = (x1 + x2) // 2
    cy = (y1 + y2) // 2
    cv2.rectangle(frame, (cx - 20, cy - 12), (cx + 12, cy + 12),
                  (245, 245, 245), 2)
    lens = np.asarray(((cx + 12, cy - 7), (cx + 24, cy - 14),
                       (cx + 24, cy + 14), (cx + 12, cy + 7)),
                      dtype=np.int32)
    cv2.polylines(frame, [lens.reshape((-1, 1, 2))], True,
                  (245, 245, 245), 2, cv2.LINE_AA)
    if not camera_on:
        cv2.line(frame, (cx - 25, cy - 20), (cx + 27, cy + 20),
                 border, 4, cv2.LINE_AA)


def _read_temperature_c():
    """Read the K230 thermal zone in degrees Celsius."""
    try:
        value = float(TEMPERATURE_PATH.read_text(encoding="ascii").strip())
        return value / 1000.0 if abs(value) >= 1000.0 else value
    except (OSError, ValueError):
        return None


def _draw_temperature(frame, temperature_c):
    """Draw xx.x degrees C immediately left of the camera button."""
    camera_x1, y1, _, y2 = _camera_button_rect(frame)
    gap = 10
    width = 112
    x2 = camera_x1 - gap
    x1 = max(8, x2 - width)
    cv2.rectangle(frame, (x1, y1), (x2, y2), (24, 24, 24), -1)
    cv2.rectangle(frame, (x1, y1), (x2, y2), (110, 110, 110), 1)

    number = "--.-" if temperature_c is None else "{:.1f}".format(temperature_c)
    scale = 0.58
    thickness = 1
    (number_width, _), _ = cv2.getTextSize(
        number, cv2.FONT_HERSHEY_SIMPLEX, scale, thickness)
    total_width = number_width + 27
    text_x = x1 + max(5, (x2 - x1 - total_width) // 2)
    baseline_y = (y1 + y2) // 2 + 7
    color = (235, 235, 235)
    cv2.putText(frame, number, (text_x, baseline_y),
                cv2.FONT_HERSHEY_SIMPLEX, scale, color, thickness,
                cv2.LINE_AA)
    degree_x = text_x + number_width + 6
    cv2.circle(frame, (degree_x, baseline_y - 14), 3, color, 1, cv2.LINE_AA)
    cv2.putText(frame, "C", (degree_x + 7, baseline_y),
                cv2.FONT_HERSHEY_SIMPLEX, scale, color, thickness,
                cv2.LINE_AA)


def _draw_rtsp_status(frame, streamer):
    """Show the true RTSP state without leaking Wi-Fi credentials."""
    if streamer is None or not streamer.config.preview:
        return
    text = streamer.url if streamer.running else streamer.diagnostic
    color = (120, 255, 120) if streamer.running else (0, 180, 255)
    cv2.rectangle(frame, (8, frame.shape[0] - 57),
                  (frame.shape[1] - 8, frame.shape[0] - 31), (24, 24, 24), -1)
    cv2.putText(frame, text[:92], (12, frame.shape[0] - 39),
                cv2.FONT_HERSHEY_SIMPLEX, 0.39, color, 1, cv2.LINE_AA)


def _draw_band_status(frame, band):
    if band is None or band.status == "OFF":
        return
    color = (80, 220, 80) if band.connected else (0, 165, 255)
    text = "BAND {}".format(band.status)
    h, w = frame.shape[:2]
    cv2.putText(frame, text, (w - 150, h - 64), cv2.FONT_HERSHEY_SIMPLEX,
                0.5, color, 1, cv2.LINE_AA)


def _draw_shutdown_countdown(frame, seconds):
    text = "Camera off in {} s".format(seconds)
    x1 = max(12, frame.shape[1] // 2 - 145)
    x2 = min(frame.shape[1] - 12, frame.shape[1] // 2 + 145)
    y1 = frame.shape[0] // 2 - 48
    y2 = frame.shape[0] // 2 + 48
    cv2.rectangle(frame, (x1, y1), (x2, y2), (24, 24, 24), -1)
    cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 165, 255), 3)
    cv2.putText(frame, text, (x1 + 18, y1 + 58),
                cv2.FONT_HERSHEY_SIMPLEX, 0.72, (0, 210, 255), 2,
                cv2.LINE_AA)


def _open_camera(attempts=6, retry_delay=0.5):
    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            cap = Sensor.Sensor(640, 480)
            if cap.isOpened():
                return cap
            cap.release()
            last_error = RuntimeError("CyberCAM camera could not be opened")
        except RuntimeError as error:
            last_error = error
        if attempt < attempts:
            print("DMS camera busy; retry {}/{}".format(
                attempt + 1, attempts), flush=True)
            time.sleep(retry_delay)
    raise last_error


def main():
    for filename in ("face_detection_320.kmodel", "prior_data_320.bin", "face_landmark.kmodel"):
        if not (HERE / filename).is_file():
            raise FileNotFoundError(str(HERE / filename))
    settings = _load_settings()
    calibration = Calibration(settings)
    tracker = AlertTracker(settings)
    detector = kpu.FACE_DETECT(str(HERE / "face_detection_320.kmodel"),
                               str(HERE / "prior_data_320.bin"), 320,
                               nncase_version="2.11")
    detector = RecoveryFaceDetector(detector)
    landmark = FaceLandmark106(HERE / "face_landmark.kmodel")
    beeper = SynthAlert(settings.alert_volume)
    band_settings = _load_band_settings()
    band_policy = BandAlertPolicy(band_settings.danger_repeat_sec)
    band = None
    touch = TouchInput()
    streamer = None
    idle_timer = CameraIdleTimer(settings.camera_idle_sec,
                                 settings.camera_shutdown_countdown_sec)
    cap = None
    hotspot = K230Hotspot()
    try:
        try:
            ap_ip = hotspot.start()
            print("DMS local AP ready: {} ({})".format(hotspot.ssid, ap_ip), flush=True)
        except HotspotError as error:
            raise RuntimeError("DMS local Wi-Fi AP is required for RTSP: {}".format(error)) from error
        # NetworkManager launches child processes.  It must finish before
        # WalnutPi creates its native display/KPU worker threads.
        Display.init()
        # Configuration is deliberately first: at this point no Sensor, KPU,
        # detector, landmark model, or audio worker has been started.
        setup_orientation = direction.get_lcd() % 4
        Display.set_rotation(setup_orientation)
        rtsp_config = show_rtsp_setup(
            Display, touch, HERE / "settings.json", Display.show,
            orientation_provider=lambda: direction.get_lcd() % 4,
            set_rotation=Display.set_rotation,
            ip_provider=lambda: hotspot.ip)
        streamer = RtspStreamer(rtsp_config, ip_provider=lambda: hotspot.ip)
        if rtsp_config.enabled:
            if streamer.start():
                print("DMS RTSP started: {}".format(streamer.url), flush=True)
            else:
                print("DMS {}".format(streamer.diagnostic), flush=True)
        # The BLE worker starts after the AP/NetworkManager child processes
        # and the setup page, and never blocks the camera loop.
        band = BleBand(band_settings)
        orientation = direction.get_lcd() % 4
        orientation_filter = OrientationStabilizer(
            orientation, settings.orientation_stable_sec)
        Display.set_rotation(orientation)
        # Camera release can lag briefly after the setup screen or a previous
        # launcher-owned process exits.  Keep the UI alive instead of exiting
        # with a non-zero status, which would make the launcher restart us.
        try:
            cap = _open_camera()
        except Exception as error:
            cap = None
            print("DMS camera deferred at startup: {}".format(
                type(error).__name__), flush=True)
        last_orientation_check = 0.0
        last_time = time.monotonic()
        next_temperature_read = 0.0
        next_rtsp_network_check = 0.0
        temperature_c = None
        camera_half_turn = False
        fps = 0.0
        while True:
            now = time.monotonic()
            if now >= next_temperature_read:
                temperature_c = _read_temperature_c()
                next_temperature_read = now + 1.0
            if streamer is not None and now >= next_rtsp_network_check:
                streamer.refresh_network()
                next_rtsp_network_check = now + 2.0
            if now - last_orientation_check >= 0.25:
                raw_orientation = direction.get_lcd() % 4
                new_orientation = orientation_filter.update(now, raw_orientation)
                last_orientation_check = now
                if new_orientation is not None:
                    orientation = new_orientation
                    Display.set_rotation(orientation)
                    camera_half_turn = False
                    detector.reset()
                    tracker.reset()
                    print("Display orientation: {}".format(orientation), flush=True)
            eye = mouth = None
            points = None
            face = None
            display_face = None
            countdown = None
            events = []
            if cap is not None:
                ok, frame = cap.read()
                if not ok:
                    raise RuntimeError("CyberCAM camera frame read failed")
                frame = prepare_inference_frame(frame, orientation)
                elapsed = max(now - last_time, 0.001)
                fps = (fps * 0.8) + (0.2 / elapsed)
                last_time = now
                faces = detector.run(frame, orientation, now)
                if faces:
                    face = max(faces, key=lambda f: f.w * f.h)
                    if face.w >= 50 and face.h >= 50:
                        # States 3 and 7 share the same 0/2 IMU values as
                        # states 5 and 1.  RetinaFace eye/mouth order resolves
                        # whether only the camera needs an extra half turn.
                        if orientation in (0, 2):
                            camera_half_turn = _face_is_upside_down(face)
                        else:
                            camera_half_turn = False
                        display_frame = orient_display_frame(
                            frame, orientation, camera_half_turn)
                        x, y, w, h = transform_rect(
                            face.x, face.y, face.w, face.h, orientation,
                            frame.shape[1], frame.shape[0], camera_half_turn)
                        display_face = SimpleNamespace(x=x, y=y, w=w, h=h)
                        # RetinaFace stays at 640x480.  The 106-point model
                        # receives the final upright face crop, so portrait
                        # states keep accurate eye and mouth coordinates.
                        points = landmark.run(display_frame, display_face)
                        metric = ratios(points)
                        if metric is not None:
                            eye, mouth = metric
                state, events = tracker.update(now, eye, mouth, calibration)
                countdown = idle_timer.update(now, face is not None)
                if countdown == 0:
                    cap.release()
                    cap = None
                    idle_timer.reset()
                    tracker.reset()
                    frame = np.zeros((480, 640, 3), dtype=np.uint8)
                    state = "CAMERA OFF"
                    events = []
                    eye = mouth = face = display_face = points = None
                    fps = 0.0
                    print("DMS camera: auto off after no face", flush=True)
            else:
                frame = np.zeros((480, 640, 3), dtype=np.uint8)
                state = "CAMERA OFF"
                fps = 0.0
                time.sleep(0.05)
            display_frame = orient_display_frame(
                frame, orientation, camera_half_turn)
            if display_face is not None and points is not None:
                color = _state_color(state)
                cv2.rectangle(display_frame, (display_face.x, display_face.y),
                              (display_face.x + display_face.w,
                               display_face.y + display_face.h), color, 2)
                _draw_face_landmarks(display_frame, points, state)
            if events:
                beeper.alert(max(level for _, level in events))
                print("DMS alert: {}".format(events), flush=True)
            beeper.update(now)
            band_command = band_policy.update(now, state, events)
            if band_command is not None:
                band.send(band_command)
                print("DMS band: send {} ({})".format(band_command, band.status), flush=True)
            message = {"NO FACE": "No face - monitoring paused",
                       "CALIBRATING": "Look ahead, eyes open, mouth closed",
                       "AWAKE": "Monitoring eyes and mouth",
                       "WARNING": "Take a break soon",
                       "DANGER": "Stop safely and rest",
                       "CAMERA OFF": "Camera off - tap camera button to start"}[state]
            for raw_x, raw_y in touch.poll():
                touch_x, touch_y = touch_to_frame(raw_x, raw_y, orientation)
                x1, y1, x2, y2 = _camera_hit_rect(display_frame)
                if x1 <= touch_x <= x2 and y1 <= touch_y <= y2:
                    if cap is None:
                        try:
                            cap = _open_camera()
                            detector.reset()
                            idle_timer.reset()
                            tracker.reset()
                            last_time = time.monotonic()
                            fps = 0.0
                            print("DMS camera: enabled", flush=True)
                        except Exception as error:
                            cap = None
                            print("DMS camera start failed: {}".format(
                                type(error).__name__), flush=True)
                    else:
                        cap.release()
                        cap = None
                        idle_timer.reset()
                        tracker.reset()
                        fps = 0.0
                        print("DMS camera: manually disabled", flush=True)
                else:
                    x1, y1, x2, y2 = _mute_hit_rect(display_frame)
                    if x1 <= touch_x <= x2 and y1 <= touch_y <= y2:
                        muted = beeper.toggle_muted()
                        print("DMS audio: {}".format(
                            "muted" if muted else "enabled"), flush=True)
            # Camera pixels and face annotations follow the sensor rotation.
            # Screen UI must be drawn afterwards in final display coordinates,
            # otherwise text is sideways in portrait orientations 1 and 3.
            _draw(display_frame, state, eye, mouth, calibration, fps, message)
            if countdown is not None and countdown > 0:
                _draw_shutdown_countdown(display_frame, countdown)
            _draw_temperature(display_frame, temperature_c)
            _draw_rtsp_status(display_frame, streamer)
            _draw_band_status(display_frame, band)
            _draw_camera_button(display_frame, cap is not None)
            _draw_mute_button(display_frame, beeper.muted)
            if streamer is not None:
                streamer.update_display_geometry(display_frame.shape[1], display_frame.shape[0], orientation)
            if SCREENSHOT_REQUEST.exists():
                if cv2.imwrite(str(SCREENSHOT_PATH), display_frame):
                    print("DMS screenshot: {}".format(SCREENSHOT_PATH), flush=True)
                else:
                    print("DMS screenshot failed", flush=True)
                try:
                    SCREENSHOT_REQUEST.unlink()
                except OSError:
                    pass
            # Offer exactly the final composited frame.  This only overwrites
            # a one-frame background queue and can never wait for RTSP I/O.
            if streamer is not None:
                streamer.offer(display_frame)
            Display.show(display_frame)
    finally:
        if streamer is not None:
            streamer.stop()
        if band is not None:
            band.close()
        hotspot.stop()
        touch.close()
        beeper.close()
        if cap is not None:
            cap.release()
        if hasattr(Display, "deinit"):
            Display.deinit()


if __name__ == "__main__":
    main()
