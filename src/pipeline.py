"""Video frame processing, virtual webcam output, snapshot, and recording pipeline."""

from __future__ import annotations

import datetime as dt
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Callable

from .config import AppConfig, StreamSettings
from .face_detector import ScrfdFaceDetector
from .focus import SoftwareFocusController

try:
    import cv2  # type: ignore
    import numpy as np  # type: ignore
except ImportError:  # pragma: no cover - handled gracefully at runtime
    cv2 = None
    np = None

try:
    from .virtual_camera import VirtualCamera, VirtualCameraError
except ImportError:  # pragma: no cover - handled gracefully at runtime
    VirtualCamera = None  # type: ignore
    VirtualCameraError = RuntimeError  # type: ignore


class FramePipeline:
    """Thread-safe frame processor feeding virtual camera, preview, snapshots, and MP4 recording."""

    VCAM_RETRY_SECONDS = 5.0
    FACE_DETECT_INTERVAL = 6
    FACE_BOX_TTL_SECONDS = 2.0

    def __init__(self, config: AppConfig, settings: StreamSettings) -> None:
        self.config = config
        self.settings = settings
        self.on_rgb_frame: Callable[[bytes, int, int], None] | None = None
        self.on_focus_command: Callable[[float], None] | None = None
        self._lock = threading.Lock()
        self._process_lock = threading.Lock()
        self._focus_controller = SoftwareFocusController()
        self._face_detector: Any = None
        self._face_detector_checked = False
        self._face_box_norm: tuple[float, float, float, float] | None = None
        self._face_box_seen_at = 0.0
        self._face_detect_counter = 0
        self._focus_target_setting = "face"
        self.active_focus_target = "center"
        self._work_face_box: tuple[float, float, float, float] | None = None
        self.latest_face_box: tuple[float, float, float, float] | None = None

        self.latest_jpeg: bytes | None = None
        self.latest_frame_bgr: Any | None = None
        self.latest_frame_time: float = 0.0
        self.total_frames: int = 0
        self.measured_fps: float = 0.0
        self.source_width: int = 0
        self.source_height: int = 0
        self._frame_times: deque[float] = deque()

        self._vcam: Any = None
        self._vcam_size: tuple[int, int, int] | None = None
        self._vcam_failed_spec: tuple[int, int, int] | None = None
        self._vcam_retry_at: float = 0.0
        self.vcam_active: bool = False
        self.vcam_device_name: str = ""
        self.vcam_error: str = ""

        self._recorder: Any = None
        self._recorder_size: tuple[int, int] | None = None
        self.is_recording: bool = False
        self.recording_path: Path | None = None
        self.recording_started_at: float | None = None
        self._sw_exp_gain: float | None = None
        self._sw_wb_gains: Any = None
        self._manual_hw_support = {
            "exposure": True,
            "balance": True,
            "focus": True,
        }

    def set_manual_hardware_support(self, support: dict) -> None:
        with self._process_lock:
            previous_focus = self._manual_hw_support["focus"]
            self._manual_hw_support = {
                key: bool(support.get(key, True))
                for key in ("exposure", "balance", "focus")
            }
            if previous_focus != self._manual_hw_support["focus"]:
                self._focus_controller.reset()

    def reset_software_focus(self) -> None:
        with self._process_lock:
            self._focus_controller.reset()
            self._face_box_norm = None
            self._face_box_seen_at = 0.0
            self._face_detect_counter = 0
            self.active_focus_target = "center"
            self._work_face_box = None
            self.latest_face_box = None

    def _ensure_face_detector(self) -> Any:
        if self._face_detector_checked:
            return self._face_detector
        self._face_detector_checked = True
        try:
            self._face_detector = ScrfdFaceDetector()
        except Exception:
            self._face_detector = None
        return self._face_detector

    @staticmethod
    def _largest_face_box(
        faces: Any, width: int, height: int
    ) -> tuple[float, float, float, float] | None:
        if faces is None or width <= 0 or height <= 0:
            return None
        best: tuple[float, float, float, float] | None = None
        best_area = 0.0
        for face in faces:
            try:
                x = float(face[0])
                y = float(face[1])
                bw = float(face[2])
                bh = float(face[3])
            except (TypeError, ValueError, IndexError):
                continue
            area = bw * bh
            if area > best_area:
                best_area = area
                best = (
                    max(0.0, min(1.0, x / width)),
                    max(0.0, min(1.0, y / height)),
                    max(0.0, min(1.0, bw / width)),
                    max(0.0, min(1.0, bh / height)),
                )
        return best

    def _detect_closest_face(
        self, frame_bgr: Any
    ) -> tuple[float, float, float, float] | None:
        detector = self._ensure_face_detector()
        if detector is None:
            return None
        try:
            return detector.detect_closest(frame_bgr)
        except Exception:
            return None

    def _update_focus_face(
        self, frame_bgr: Any, now: float
    ) -> tuple[float, float, float, float] | None:
        self._face_detect_counter += 1
        should_detect = (
            self._face_box_norm is None
            or self._face_detect_counter >= self.FACE_DETECT_INTERVAL
            or now - self._face_box_seen_at > self.FACE_BOX_TTL_SECONDS
        )
        if should_detect:
            self._face_detect_counter = 0
            box = self._detect_closest_face(frame_bgr)
            if box is not None:
                self._face_box_norm = box
                self._face_box_seen_at = now
        if (
            self._face_box_norm is not None
            and now - self._face_box_seen_at <= self.FACE_BOX_TTL_SECONDS
        ):
            return self._face_box_norm
        self._face_box_norm = None
        return None

    def _focus_sharpness(
        self,
        frame_bgr: Any,
        face_box: tuple[float, float, float, float] | None = None,
    ) -> float:
        h, w = frame_bgr.shape[:2]
        if face_box is not None:
            fx, fy, fw, fh = face_box
            pad_x = fw * 0.25
            pad_y = fh * 0.25
            x0 = int(max(0.0, fx - pad_x) * w)
            y0 = int(max(0.0, fy - pad_y) * h)
            x1 = int(min(1.0, fx + fw + pad_x) * w)
            y1 = int(min(1.0, fy + fh + pad_y) * h)
            if x1 <= x0:
                x1 = min(w, x0 + 1)
            if y1 <= y0:
                y1 = min(h, y0 + 1)
        else:
            y0 = int(h * 0.2)
            y1 = max(y0 + 1, int(h * 0.8))
            x0 = int(w * 0.2)
            x1 = max(x0 + 1, int(w * 0.8))
        roi = frame_bgr[y0:y1, x0:x1]
        small = cv2.resize(roi, (160, 120), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        lap = cv2.Laplacian(gray, cv2.CV_32F)
        mean = float(gray.mean())
        return float(lap.var()) / max(mean * mean, 1.0)

    def _apply_software_auto(self, frame_bgr: Any) -> Any:
        s = self.settings
        self._work_face_box = None
        exp_auto = s.exposure_mode == "software_auto"
        exp_manual = (
            s.exposure_mode == "manual" and not self._manual_hw_support["exposure"]
        )
        wb_auto = s.balance_mode == "software_auto"
        wb_manual = (
            s.balance_mode == "manual" and not self._manual_hw_support["balance"]
        )
        focus_auto = s.focus_mode == "software_auto"
        focus_hw_supported = self._manual_hw_support["focus"]
        focus_manual = s.focus_mode == "manual" and not focus_hw_supported
        if s.focus_target != self._focus_target_setting:
            self._focus_target_setting = s.focus_target
            self._focus_controller.reset()
            self._face_box_norm = None
            self._face_box_seen_at = 0.0
        if not (focus_auto and focus_hw_supported):
            self._focus_controller.reset()
        if not (
            exp_auto or exp_manual or wb_auto or wb_manual or focus_auto or focus_manual
        ):
            self._sw_exp_gain = None
            self._sw_wb_gains = None
            return frame_bgr
        work = frame_bgr
        if exp_auto:
            mean_luma = float(work.mean())
            target_gain = max(0.5, min(2.2, 128.0 / max(mean_luma, 1.0)))
            if self._sw_exp_gain is None:
                self._sw_exp_gain = target_gain
            else:
                self._sw_exp_gain = self._sw_exp_gain * 0.82 + target_gain * 0.18
            work = cv2.convertScaleAbs(work, alpha=self._sw_exp_gain, beta=0)
        elif exp_manual:
            self._sw_exp_gain = None
            factor = 0.25 + (s.exposure_value / 100.0) * 1.5
            work = cv2.convertScaleAbs(work, alpha=factor, beta=0)
        else:
            self._sw_exp_gain = None
        if wb_auto:
            channel_means = work.mean(axis=(0, 1))
            avg = float(channel_means.mean())
            raw = np.clip(avg / np.maximum(channel_means, 1.0), 0.5, 2.0).astype(
                np.float32
            )
            if self._sw_wb_gains is None:
                self._sw_wb_gains = raw
            else:
                self._sw_wb_gains = self._sw_wb_gains * 0.85 + raw * 0.15
            scaled = work.astype(np.float32) * self._sw_wb_gains.reshape(1, 1, 3)
            work = np.clip(scaled, 0, 255).astype(np.uint8)
        elif wb_manual:
            self._sw_wb_gains = None
            warmth = max(-1.0, min(1.0, (s.balance_temperature - 5000.0) / 3000.0))
            gains = np.array(
                [1.0 - 0.25 * warmth, 1.0, 1.0 + 0.25 * warmth], dtype=np.float32
            )
            scaled = work.astype(np.float32) * gains.reshape(1, 1, 3)
            work = np.clip(scaled, 0, 255).astype(np.uint8)
        else:
            self._sw_wb_gains = None
        if focus_auto:
            if focus_hw_supported:
                now = time.monotonic()
                face_box = None
                if s.focus_target == "face":
                    face_box = self._update_focus_face(work, now)
                self.active_focus_target = "face" if face_box is not None else "center"
                self._work_face_box = face_box
                score = self._focus_sharpness(work, face_box)
                command = self._focus_controller.update(score, now)
                if command is not None and self.on_focus_command is not None:
                    self.on_focus_command(command)
            else:
                small = cv2.resize(work, (160, 120), interpolation=cv2.INTER_AREA)
                gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
                sharpness = float(cv2.Laplacian(gray, cv2.CV_32F).var())
                if sharpness < 200.0:
                    amount = min(0.8, max(0.15, (200.0 - sharpness) / 200.0 * 0.8))
                    blurred = cv2.GaussianBlur(work, (0, 0), 1.0)
                    work = cv2.addWeighted(work, 1.0 + amount, blurred, -amount, 0)
        elif focus_manual:
            amount = (s.focus_value / 100.0) * 1.5
            if amount > 0.01:
                blurred = cv2.GaussianBlur(work, (0, 0), 1.0)
                work = cv2.addWeighted(work, 1.0 + amount, blurred, -amount, 0)
        return work

    @staticmethod
    def _effective_vcam_spec(width: int, height: int, fps: int) -> tuple[int, int, int]:
        if VirtualCamera is None:
            return (width, height, fps)
        try:
            return VirtualCamera.output_spec(width, height, fps)
        except Exception:
            return (width, height, fps)

    def _ensure_vcam(self, width: int, height: int, fps: int) -> None:
        if not self.config.enable_vcam:
            self._close_vcam()
            self._vcam_failed_spec = None
            return
        if VirtualCamera is None:
            self.vcam_active = False
            self.vcam_error = "virtual camera backend is unavailable"
            return

        target_spec = self._effective_vcam_spec(width, height, fps)
        if self._vcam is not None and self._vcam_size == target_spec:
            return

        if self._vcam is not None:
            self._close_vcam()
        now = time.monotonic()
        if self._vcam_failed_spec == target_spec and now < self._vcam_retry_at:
            return

        kwargs: dict[str, Any] = {
            "width": target_spec[0],
            "height": target_spec[1],
            "fps": target_spec[2],
        }
        if self.config.vcam_device:
            kwargs["device"] = self.config.vcam_device

        try:
            self._vcam = VirtualCamera(**kwargs)
            self._vcam_size = target_spec
            self._vcam_failed_spec = None
            self._vcam_retry_at = 0.0
            self.vcam_active = True
            self.vcam_device_name = getattr(self._vcam, "device", "Virtual Camera")
            self.vcam_error = ""
        except Exception as exc:  # pragma: no cover - depends on OS virtual cam driver
            self._vcam = None
            self._vcam_size = None
            self.vcam_active = False
            self.vcam_device_name = ""
            self.vcam_error = str(exc)
            self._vcam_failed_spec = target_spec
            self._vcam_retry_at = now + self.VCAM_RETRY_SECONDS

    def _close_vcam(self) -> None:
        if self._vcam is not None:
            try:
                self._vcam.close()
            except Exception:
                pass
        self._vcam = None
        self._vcam_size = None
        self.vcam_active = False

    def _apply_transforms(self, frame_bgr: Any) -> Any:
        rot = self.settings.rotation
        if rot == 90:
            frame_bgr = cv2.rotate(frame_bgr, cv2.ROTATE_90_CLOCKWISE)
        elif rot == 180:
            frame_bgr = cv2.rotate(frame_bgr, cv2.ROTATE_180)
        elif rot == 270:
            frame_bgr = cv2.rotate(frame_bgr, cv2.ROTATE_90_COUNTERCLOCKWISE)

        if self.settings.flip_h and self.settings.flip_v:
            frame_bgr = cv2.flip(frame_bgr, -1)
        elif self.settings.flip_h:
            frame_bgr = cv2.flip(frame_bgr, 1)
        elif self.settings.flip_v:
            frame_bgr = cv2.flip(frame_bgr, 0)

        if self.settings.zoom > 1.01:
            zh, zw = frame_bgr.shape[:2]
            crop_w = max(2, int(round(zw / self.settings.zoom)))
            crop_h = max(2, int(round(zh / self.settings.zoom)))
            x1 = max(
                0, min(zw - crop_w, int(round((zw - crop_w) * self.settings.zoom_x)))
            )
            y1 = max(
                0, min(zh - crop_h, int(round((zh - crop_h) * self.settings.zoom_y)))
            )
            frame_bgr = frame_bgr[y1 : y1 + crop_h, x1 : x1 + crop_w]

        frame_bgr = self._apply_software_auto(frame_bgr)

        if self.settings.brightness != 0 or abs(self.settings.contrast - 1.0) > 0.01:
            frame_bgr = cv2.convertScaleAbs(
                frame_bgr, alpha=self.settings.contrast, beta=self.settings.brightness
            )

        if self.settings.grayscale:
            gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
            frame_bgr = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
        elif abs(self.settings.saturation - 1.0) > 0.01:
            hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV).astype(np.float32)
            hsv[:, :, 1] = np.clip(hsv[:, :, 1] * self.settings.saturation, 0, 255)
            frame_bgr = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)

        if self.settings.sharpness > 0.01:
            blurred = cv2.GaussianBlur(frame_bgr, (0, 0), sigmaX=1.5)
            frame_bgr = cv2.addWeighted(
                frame_bgr,
                1.0 + self.settings.sharpness,
                blurred,
                -self.settings.sharpness,
                0,
            )

        h, w = frame_bgr.shape[:2]
        target_w, target_h = self.settings.width, self.settings.height
        framing = self.settings.framing
        if (w, h) != (target_w, target_h):
            if framing == "stretch":
                out = cv2.resize(
                    frame_bgr,
                    (target_w, target_h),
                    interpolation=cv2.INTER_LINEAR,
                )
                self.latest_face_box = self._map_box_to_output(
                    self._work_face_box, w, h, target_w, target_h, framing
                )
                return out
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
                else:
                    x_off = max(0, (new_w - target_w) // 2)
                    y_off = max(0, (new_h - target_h) // 2)
                out = resized[y_off : y_off + target_h, x_off : x_off + target_w]
                self.latest_face_box = self._map_box_to_output(
                    self._work_face_box, w, h, target_w, target_h, framing
                )
                return out
            scale = min(target_w / w, target_h / h)
            new_w = max(1, int(round(w * scale)))
            new_h = max(1, int(round(h * scale)))
            resized = cv2.resize(
                frame_bgr, (new_w, new_h), interpolation=cv2.INTER_LINEAR
            )
            if (new_w, new_h) == (target_w, target_h):
                self.latest_face_box = self._map_box_to_output(
                    self._work_face_box, w, h, target_w, target_h, framing
                )
                return resized
            canvas = np.zeros((target_h, target_w, 3), dtype=np.uint8)
            x_off = (target_w - new_w) // 2
            y_off = (target_h - new_h) // 2
            canvas[y_off : y_off + new_h, x_off : x_off + new_w] = resized
            self.latest_face_box = self._map_box_to_output(
                self._work_face_box, w, h, target_w, target_h, framing
            )
            return canvas
        self.latest_face_box = self._work_face_box
        return frame_bgr

    @staticmethod
    def _map_box_to_output(
        box: tuple[float, float, float, float] | None,
        src_w: int,
        src_h: int,
        target_w: int,
        target_h: int,
        framing: str,
    ) -> tuple[float, float, float, float] | None:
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

    def _draw_preview_face_box(self, frame_bgr: Any) -> Any:
        box = self.latest_face_box
        if box is None:
            return frame_bgr
        h, w = frame_bgr.shape[:2]
        if h <= 0 or w <= 0:
            return frame_bgr
        x, y, bw, bh = box
        x1 = int(round(x * w))
        y1 = int(round(y * h))
        x2 = int(round((x + bw) * w))
        y2 = int(round((y + bh) * h))
        thickness = max(2, int(round(min(w, h) * 0.006)))
        color = (0, 255, 0)
        preview = frame_bgr.copy()
        cv2.rectangle(preview, (x1, y1), (x2, y2), color, thickness)
        return preview

    def _apply_overlay(self, frame_bgr: Any) -> Any:
        text = self.settings.overlay_text.strip()
        if not text:
            return frame_bgr
        if "{time}" in text:
            text = text.replace(
                "{time}", dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            )
        h, w = frame_bgr.shape[:2]
        if h <= 0 or w <= 0:
            return frame_bgr
        font = cv2.FONT_HERSHEY_SIMPLEX
        margin = max(10, int(round(min(w, h) * 0.025)))
        scale = max(0.4, min(1.6, w / 1000.0))
        while True:
            thickness = max(1, int(round(scale * 2)))
            shadow_offset = max(1, int(round(scale * 1.5)))
            padding = margin + thickness + shadow_offset + 2
            max_w = max(1, w - 2 * padding)
            max_h = max(1, h - 2 * padding)
            lines: list[str] = []
            for raw_line in text.splitlines() or [text]:
                current = ""
                for word in raw_line.split(" "):
                    candidate = word if not current else f"{current} {word}"
                    candidate_w = cv2.getTextSize(candidate, font, scale, thickness)[0][
                        0
                    ]
                    if not current or candidate_w <= max_w:
                        current = candidate
                    else:
                        lines.append(current)
                        current = word
                lines.append(current)
            metrics = [cv2.getTextSize(line, font, scale, thickness) for line in lines]
            gap = max(2, int(round(scale * 6)))
            text_w = max((m[0][0] for m in metrics), default=0)
            total_h = sum(m[0][1] + m[1] for m in metrics) + gap * (len(metrics) - 1)
            if scale <= 0.1 or (text_w <= max_w and total_h <= max_h):
                break
            scale *= 0.9
        pos = self.settings.overlay_position
        top = pos.startswith("top")
        left = pos.endswith("left")
        cursor_y = padding if top else h - padding - total_h
        mask = np.zeros((h, w), dtype=np.uint8)
        for line, ((line_w, line_h), baseline) in zip(lines, metrics):
            x = padding if left else w - padding - line_w
            y = cursor_y + line_h
            x = max(padding, min(w - padding - line_w, x))
            y = max(line_h, min(h - padding - baseline, y))
            cv2.putText(
                mask,
                line,
                (x, y),
                font,
                scale,
                255,
                thickness,
                cv2.LINE_AA,
            )
            cursor_y += line_h + baseline + gap
        shadow = np.zeros_like(mask)
        if shadow_offset > 0:
            shadow[shadow_offset:, shadow_offset:] = mask[
                :-shadow_offset, :-shadow_offset
            ]
        shadow_idx = shadow > 0
        if np.any(shadow_idx):
            alpha = (shadow[shadow_idx].astype(np.float32) / 255.0 * 0.75)[:, None]
            frame_bgr[shadow_idx] = (
                frame_bgr[shadow_idx].astype(np.float32) * (1.0 - alpha)
            ).astype(np.uint8)
        fill_idx = mask > 0
        if np.any(fill_idx):
            alpha = (mask[fill_idx].astype(np.float32) / 255.0)[:, None]
            frame_bgr[fill_idx] = (
                frame_bgr[fill_idx].astype(np.float32) * (1.0 - alpha) + 255.0 * alpha
            ).astype(np.uint8)
        return frame_bgr

    def _record_frame_timing(self) -> None:
        now = time.monotonic()
        with self._lock:
            self.latest_frame_time = now
            self.total_frames += 1
            self._frame_times.append(now)
            while len(self._frame_times) > 1 and now - self._frame_times[0] > 2.0:
                self._frame_times.popleft()
            if len(self._frame_times) >= 2:
                span = self._frame_times[-1] - self._frame_times[0]
                self.measured_fps = (
                    round((len(self._frame_times) - 1) / span, 1) if span > 0 else 0.0
                )
            else:
                self.measured_fps = 0.0

    def _process_bgr_locked(
        self,
        frame_bgr: Any,
        source_jpeg: bytes | None = None,
        encode_preview: bool = True,
    ) -> bytes:
        sh, sw = frame_bgr.shape[:2]
        with self._lock:
            self.source_width = int(sw)
            self.source_height = int(sh)
        frame_bgr = self._apply_transforms(frame_bgr)
        frame_bgr = self._apply_overlay(frame_bgr)
        h, w = frame_bgr.shape[:2]

        self._ensure_vcam(w, h, self.settings.fps)
        if self._vcam is not None:
            try:
                self._vcam.send(frame_bgr)
            except Exception as exc:
                self.vcam_error = str(exc)
                self._close_vcam()
                self._vcam_failed_spec = self._effective_vcam_spec(
                    w, h, self.settings.fps
                )
                self._vcam_retry_at = time.monotonic() + self.VCAM_RETRY_SECONDS

        if self.on_rgb_frame is not None:
            preview_frame = self._draw_preview_face_box(frame_bgr)
            frame_rgb = cv2.cvtColor(preview_frame, cv2.COLOR_BGR2RGB)
            self.on_rgb_frame(frame_rgb.tobytes(), w, h)

        if self.is_recording and self._recorder is not None:
            rec_frame = frame_bgr
            if self._recorder_size and (w, h) != self._recorder_size:
                rec_frame = cv2.resize(frame_bgr, self._recorder_size)
            self._recorder.write(rec_frame)

        with self._lock:
            self.latest_frame_bgr = frame_bgr
        if not encode_preview:
            with self._lock:
                self.latest_jpeg = None
            return b""

        needs_reencode = (
            source_jpeg is None
            or self._has_image_adjustments()
            or (w, h) != (self.settings.width, self.settings.height)
        )
        if needs_reencode:
            ok, encoded = cv2.imencode(
                ".jpg",
                frame_bgr,
                [int(cv2.IMWRITE_JPEG_QUALITY), self.settings.quality],
            )
            out_jpeg = encoded.tobytes() if ok else (source_jpeg or b"")
        else:
            out_jpeg = source_jpeg or b""

        with self._lock:
            if out_jpeg:
                self.latest_jpeg = out_jpeg
        return out_jpeg

    def _has_image_adjustments(self) -> bool:
        s = self.settings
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
            or bool(s.overlay_text.strip())
        )

    def process_bgr(self, frame_bgr: Any, encode_preview: bool = True) -> bytes:
        """Process a decoded BGR frame (e.g. from native H.264), return preview JPEG."""
        with self._process_lock:
            self._record_frame_timing()
            if cv2 is None or np is None:
                with self._lock:
                    return self.latest_jpeg or b""
            return self._process_bgr_locked(
                frame_bgr, source_jpeg=None, encode_preview=encode_preview
            )

    def process_jpeg(self, jpeg_bytes: bytes) -> bytes:
        """Decode incoming JPEG, apply transforms, feed virtual cam & recorder, return preview JPEG."""
        with self._process_lock:
            self._record_frame_timing()

            if cv2 is None or np is None:
                with self._lock:
                    self.latest_jpeg = jpeg_bytes
                return jpeg_bytes

            arr = np.frombuffer(jpeg_bytes, dtype=np.uint8)
            frame_bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if frame_bgr is None:
                with self._lock:
                    return self.latest_jpeg or jpeg_bytes

            return self._process_bgr_locked(frame_bgr, source_jpeg=jpeg_bytes)

    def save_snapshot(self) -> Path:
        """Save the latest frame as a JPEG file in `config.output_dir`."""
        with self._lock:
            jpeg = self.latest_jpeg
            frame = self.latest_frame_bgr
        if not jpeg and frame is None:
            raise RuntimeError("No video frame available yet")
        if jpeg:
            data = jpeg
        else:
            if cv2 is None:
                raise RuntimeError("No video frame available yet")
            ok, encoded = cv2.imencode(
                ".jpg",
                frame,
                [int(cv2.IMWRITE_JPEG_QUALITY), self.settings.quality],
            )
            if not ok:
                raise RuntimeError("Failed to encode snapshot")
            data = encoded.tobytes()
        self.config.output_dir.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        path = self.config.output_dir / f"snapshot_{stamp}.jpg"
        path.write_bytes(data)
        return path

    def start_recording(self) -> Path:
        """Start recording the processed stream to an MP4 file."""
        if cv2 is None:
            raise RuntimeError("opencv-python is required for recording")
        with self._process_lock:
            with self._lock:
                if self.is_recording and self.recording_path is not None:
                    return self.recording_path
            self.config.output_dir.mkdir(parents=True, exist_ok=True)
            stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
            path = self.config.output_dir / f"recording_{stamp}.mp4"
            fourcc = cv2.VideoWriter_fourcc(*"mp4v")
            size = (self.settings.width, self.settings.height)
            writer = cv2.VideoWriter(str(path), fourcc, float(self.settings.fps), size)
            if not writer.isOpened():
                raise RuntimeError(f"Failed to open video writer for {path}")
            with self._lock:
                self._recorder = writer
                self._recorder_size = size
                self.is_recording = True
                self.recording_path = path
                self.recording_started_at = time.monotonic()
            return path

    def stop_recording(self) -> Path | None:
        """Stop an active recording and finalize the MP4 file."""
        with self._process_lock:
            with self._lock:
                if not self.is_recording:
                    return None
            if self._recorder is not None:
                try:
                    self._recorder.release()
                except Exception:
                    pass
            with self._lock:
                finished_path = self.recording_path
                self._recorder = None
                self._recorder_size = None
                self.is_recording = False
                self.recording_started_at = None
            return finished_path

    def get_status(self) -> dict:
        """Return a JSON-serializable snapshot of pipeline status."""
        with self._lock:
            connected = (
                self.latest_frame_time > 0
                and (time.monotonic() - self.latest_frame_time) < 3.0
            )
            rec_duration = (
                round(time.monotonic() - self.recording_started_at, 1)
                if self.is_recording and self.recording_started_at is not None
                else 0.0
            )
            return {
                "connected": connected,
                "fps": self.measured_fps if connected else 0.0,
                "total_frames": self.total_frames,
                "source_width": self.source_width,
                "source_height": self.source_height,
                "vcam_enabled": self.config.enable_vcam,
                "vcam_active": self.vcam_active,
                "vcam_device": self.vcam_device_name,
                "vcam_error": self.vcam_error,
                "is_recording": self.is_recording,
                "recording_file": str(self.recording_path)
                if self.recording_path
                else "",
                "recording_duration": rec_duration,
                "output_dir": str(self.config.output_dir),
                "focus_target": self.active_focus_target,
                "settings": self.settings.to_dict(),
            }

    def close(self) -> None:
        """Release virtual camera and video writer resources."""
        self.stop_recording()
        with self._process_lock:
            self._close_vcam()
