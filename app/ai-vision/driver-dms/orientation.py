"""Display and touch transforms for the four CyberCAM screen orientations."""

import numpy as np


def prepare_inference_frame(frame, orientation):
    """Keep the KPU input at its validated 640x480 shape.

    The board FACE_DETECT path loses detections when fed a 480x640 array.
    Front-flipped mode 2 remains a same-size horizontal mirror.
    """
    orientation = int(orientation) % 4
    if orientation == 2:
        return np.ascontiguousarray(frame[:, ::-1])
    return frame


def orient_display_frame(frame, orientation, half_turn=False):
    """Rotate the annotated 640x480 frame into final display coordinates."""
    orientation = int(orientation) % 4
    if orientation in (0, 2):
        result = frame
    else:
        result = np.ascontiguousarray(np.rot90(frame, k=(-orientation) % 4))
    if half_turn:
        result = np.ascontiguousarray(np.rot90(result, k=2))
    return result


def transform_point(x, y, orientation, source_width, source_height,
                    half_turn=False):
    """Map a camera-space point into the final display image."""
    orientation = int(orientation) % 4
    if orientation in (0, 2):
        tx, ty = float(x), float(y)
        target_width, target_height = source_width, source_height
    elif orientation == 1:  # clockwise 90 degrees
        tx, ty = source_height - 1 - float(y), float(x)
        target_width, target_height = source_height, source_width
    else:  # counter-clockwise 90 degrees
        tx, ty = float(y), source_width - 1 - float(x)
        target_width, target_height = source_height, source_width
    if half_turn:
        tx = target_width - 1 - tx
        ty = target_height - 1 - ty
    return tx, ty


def transform_rect(x, y, width, height, orientation,
                   source_width, source_height, half_turn=False):
    """Map a camera-space rectangle into the final display image."""
    corners = (
        transform_point(x, y, orientation, source_width, source_height, half_turn),
        transform_point(x + width, y, orientation, source_width, source_height, half_turn),
        transform_point(x, y + height, orientation, source_width, source_height, half_turn),
        transform_point(x + width, y + height, orientation,
                        source_width, source_height, half_turn),
    )
    xs = [point[0] for point in corners]
    ys = [point[1] for point in corners]
    left, top = int(round(min(xs))), int(round(min(ys)))
    right, bottom = int(round(max(xs))), int(round(max(ys)))
    return left, top, max(1, right - left), max(1, bottom - top)


def touch_to_frame(x, y, orientation, panel_width=480, panel_height=640):
    """Map fixed panel touch coordinates into Display.show() image coordinates."""
    orientation = int(orientation) % 4
    actual_rotation = (5 - orientation) % 4  # CyberCAM portrait-panel offset.
    x = max(0, min(panel_width - 1, int(x)))
    y = max(0, min(panel_height - 1, int(y)))
    if actual_rotation == 0:
        return x, y
    if actual_rotation == 1:
        return y, panel_width - 1 - x
    if actual_rotation == 2:
        return panel_width - 1 - x, panel_height - 1 - y
    return panel_height - 1 - y, x


def frame_size(orientation, panel_width=480, panel_height=640):
    return ((panel_height, panel_width) if int(orientation) % 2 == 0
            else (panel_width, panel_height))
