"""Pure image-processing transforms applied to decoded camera frames.

This module has no dependencies on sockets, the pipeline, or the UI: it only
takes a BGR frame and a :class:`src.config.StreamSettings` and returns a new
frame. Keeping it here means image-processing changes (e.g. a new filter or a
different resize strategy) cannot break networking or window layout code.

All functions are deterministic and side-effect free: the input frame is never
mutated in place.
"""

from __future__ import annotations

from typing import Any, Optional, Tuple

try:
    import cv2  # type: ignore
    import numpy as np  # type: ignore
except ImportError:  # pragma: no cover - handled gracefully at runtime
    cv2 = None
    np = None

from .config import StreamSettings

# A normalized box is (x, y, width, height) with all components in [0, 1].
NormalizedBox = Optional[Tuple[float, float, float, float]]


def apply_geometry(frame_bgr: Any, settings: StreamSettings) -> Any:
    """Apply rotation, flip, and zoom/pan crop to ``frame_bgr``.

    Returns a new array; the input is never mutated in place.
    """
    rot = settings.rotation
    if rot == 90:
        frame_bgr = cv2.rotate(frame_bgr, cv2.ROTATE_90_CLOCKWISE)
    elif rot == 180:
        frame_bgr = cv2.rotate(frame_bgr, cv2.ROTATE_180)
    elif rot == 270:
        frame_bgr = cv2.rotate(frame_bgr, cv2.ROTATE_90_COUNTERCLOCKWISE)

    if settings.flip_h and settings.flip_v:
        frame_bgr = cv2.flip(frame_bgr, -1)
    elif settings.flip_h:
        frame_bgr = cv2.flip(frame_bgr, 1)
    elif settings.flip_v:
        frame_bgr = cv2.flip(frame_bgr, 0)

    if settings.zoom > 1.01:
        zh, zw = frame_bgr.shape[:2]
        crop_w = max(2, int(round(zw / settings.zoom)))
        crop_h = max(2, int(round(zh / settings.zoom)))
        x1 = max(0, min(zw - crop_w, int(round((zw - crop_w) * settings.zoom_x))))
        y1 = max(0, min(zh - crop_h, int(round((zh - crop_h) * settings.zoom_y))))
        frame_bgr = frame_bgr[y1 : y1 + crop_h, x1 : x1 + crop_w]

    return frame_bgr


def apply_adjustments(
    frame_bgr: Any,
    settings: StreamSettings,
    face_box: NormalizedBox = None,
) -> Tuple[Any, NormalizedBox]:
    """Apply brightness/contrast, saturation/grayscale, sharpness, and framing.

    Returns ``(processed_frame, face_box_in_output_coords)`` where the face box
    (if given in normalized input coordinates) is remapped to normalized
    coordinates of the output frame according to the active framing mode.
    """
    if settings.brightness != 0 or abs(settings.contrast - 1.0) > 0.01:
        frame_bgr = cv2.convertScaleAbs(
            frame_bgr, alpha=settings.contrast, beta=settings.brightness
        )

    if settings.grayscale:
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        frame_bgr = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    elif abs(settings.saturation - 1.0) > 0.01:
        hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV).astype(np.float32)
        hsv[:, :, 1] = np.clip(hsv[:, :, 1] * settings.saturation, 0, 255)
        frame_bgr = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)

    if settings.sharpness > 0.01:
        blurred = cv2.GaussianBlur(frame_bgr, (0, 0), sigmaX=1.5)
        frame_bgr = cv2.addWeighted(
            frame_bgr,
            1.0 + settings.sharpness,
            blurred,
            -settings.sharpness,
            0,
        )

    h, w = frame_bgr.shape[:2]
    target_w, target_h = settings.width, settings.height
    framing = settings.framing
    if (w, h) != (target_w, target_h):
        if framing == "stretch":
            out = cv2.resize(
                frame_bgr, (target_w, target_h), interpolation=cv2.INTER_LINEAR
            )
            return out, _map_box_to_output(face_box, w, h, target_w, target_h, framing)
        if framing.startswith("fill"):
            scale = max(target_w / w, target_h / h)
            new_w = max(target_w, int(round(w * scale)))
            new_h = max(target_h, int(round(h * scale)))
            resized = cv2.resize(
                frame_bgr, (new_w, new_h), interpolation=cv2.INTER_LINEAR
            )
            if framing == "fill-left":
                x_off = 0
                y_off = max(0, (new_h - target_h) // 2)
            elif framing == "fill-right":
                x_off = max(0, new_w - target_w)
                y_off = max(0, (new_h - target_h) // 2)
            elif framing == "fill-top":
                x_off = max(0, (new_w - target_w) // 2)
                y_off = 0
            elif framing == "fill-bottom":
                x_off = max(0, (new_w - target_w) // 2)
                y_off = max(0, new_h - target_h)
            else:  # "fill"
                x_off = max(0, (new_w - target_w) // 2)
                y_off = max(0, (new_h - target_h) // 2)
            out = resized[y_off : y_off + target_h, x_off : x_off + target_w]
            return out, _map_box_to_output(face_box, w, h, target_w, target_h, framing)
        scale = min(target_w / w, target_h / h)
        new_w = max(1, int(round(w * scale)))
        new_h = max(1, int(round(h * scale)))
        resized = cv2.resize(frame_bgr, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
        if (new_w, new_h) == (target_w, target_h):
            return resized, _map_box_to_output(
                face_box, w, h, target_w, target_h, framing
            )
        canvas = np.zeros((target_h, target_w, 3), dtype=np.uint8)
        x_off = (target_w - new_w) // 2
        y_off = (target_h - new_h) // 2
        canvas[y_off : y_off + new_h, x_off : x_off + new_w] = resized
        return canvas, _map_box_to_output(face_box, w, h, target_w, target_h, framing)
    return frame_bgr, face_box


def apply_transforms(
    frame_bgr: Any,
    settings: StreamSettings,
    face_box: NormalizedBox = None,
) -> Tuple[Any, NormalizedBox]:
    """Apply the full geometric + adjustment pipeline to ``frame_bgr``.

    This is a convenience wrapper around :func:`apply_geometry` followed by
    :func:`apply_adjustments`. It does NOT apply software auto-exposure,
    white-balance, or focus (those own pipeline state and live in
    :class:`src.pipeline.FramePipeline`).

    Returns ``(processed_frame, face_box_in_output_coords)``.
    """
    frame_bgr = apply_geometry(frame_bgr, settings)
    return apply_adjustments(frame_bgr, settings, face_box)


def _map_box_to_output(
    box: NormalizedBox,
    src_w: int,
    src_h: int,
    target_w: int,
    target_h: int,
    framing: str,
) -> NormalizedBox:
    """Remap a normalized box from source coordinates to output coordinates."""
    if box is None or src_w <= 0 or src_h <= 0:
        return None
    norm_x, norm_y, norm_w, norm_h = box
    x0 = norm_x * src_w
    y0 = norm_y * src_h
    x1 = (norm_x + norm_w) * src_w
    y1 = (norm_y + norm_h) * src_h
    if framing == "stretch":
        out_x0 = x0 * target_w / src_w
        out_y0 = y0 * target_h / src_h
        out_x1 = x1 * target_w / src_w
        out_y1 = y1 * target_h / src_h
    elif framing.startswith("fill"):
        scale = max(target_w / src_w, target_h / src_h)
        new_w = max(target_w, int(round(src_w * scale)))
        new_h = max(target_h, int(round(src_h * scale)))
        if framing == "fill-left":
            x_off = 0
            y_off = max(0, (new_h - target_h) // 2)
        elif framing == "fill-right":
            x_off = max(0, new_w - target_w)
            y_off = max(0, (new_h - target_h) // 2)
        elif framing == "fill-top":
            x_off = max(0, (new_w - target_w) // 2)
            y_off = 0
        elif framing == "fill-bottom":
            x_off = max(0, (new_w - target_w) // 2)
            y_off = max(0, new_h - target_h)
        else:
            x_off = max(0, (new_w - target_w) // 2)
            y_off = max(0, (new_h - target_h) // 2)
        out_x0 = x0 * scale - x_off
        out_y0 = y0 * scale - y_off
        out_x1 = x1 * scale - x_off
        out_y1 = y1 * scale - y_off
    else:
        scale = min(target_w / src_w, target_h / src_h)
        new_w = max(1, int(round(src_w * scale)))
        new_h = max(1, int(round(src_h * scale)))
        x_off = (target_w - new_w) // 2
        y_off = (target_h - new_h) // 2
        out_x0 = x0 * scale + x_off
        out_y0 = y0 * scale + y_off
        out_x1 = x1 * scale + x_off
        out_y1 = y1 * scale + y_off
    out_x0 = max(0.0, min(float(target_w), out_x0)) / target_w
    out_y0 = max(0.0, min(float(target_h), out_y0)) / target_h
    out_x1 = max(0.0, min(float(target_w), out_x1)) / target_w
    out_y1 = max(0.0, min(float(target_h), out_y1)) / target_h
    if out_x1 <= out_x0 or out_y1 <= out_y0:
        return None
    return (out_x0, out_y0, out_x1 - out_x0, out_y1 - out_y0)


def has_image_adjustments(settings: StreamSettings) -> bool:
    """Return True if any transform would modify pixel values (not pure passthrough).

    Note: this covers geometric/color/sharpness transforms and framing, but not
    the text overlay (applied separately by the pipeline). Callers that also
    gate re-encoding on the overlay should OR in ``bool(settings.overlay_text.strip())``.
    """
    s = settings
    return (
        s.rotation != 0
        or s.flip_h
        or s.flip_v
        or s.brightness != 0
        or abs(s.contrast - 1.0) > 0.01
        or abs(s.saturation - 1.0) > 0.01
        or s.zoom > 1.01
        or s.sharpness > 0.01
        or s.grayscale
        or s.framing != "fit"
    )
