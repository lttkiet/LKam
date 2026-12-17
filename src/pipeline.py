"""Video frame processing, virtual webcam output, snapshot, and recording pipeline."""

from __future__ import annotations

import contextlib
import datetime as dt
import threading
import time
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import transforms
from .config import AppConfig, StreamSettings
from .face_detector import ScrfdFaceDetector
from .focus import SoftwareFocusController
from .sinks import Mp4Recorder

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

_BACKEND_ERRORS: tuple[type[Exception], ...] = (
    AttributeError,
    OSError,
    RuntimeError,
    TypeError,
    ValueError,
)
if cv2 is not None and hasattr(cv2, "error"):
    _BACKEND_ERRORS = (*_BACKEND_ERRORS, cv2.error)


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
            with self._lock:
                self.active_focus_target = "center"
            self._work_face_box = None
            self.latest_face_box = None

    def _ensure_face_detector(self) -> Any:
        if self._face_detector_checked:
            return self._face_detector
        self._face_detector_checked = True
        try:
            self._face_detector = ScrfdFaceDetector()
        except _BACKEND_ERRORS:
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
        except _BACKEND_ERRORS:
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
                active_target = "face" if face_box is not None else "center"
                with self._lock:
                    self.active_focus_target = active_target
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
        except _BACKEND_ERRORS:
            return (width, height, fps)

    def _ensure_vcam(self, width: int, height: int, fps: int) -> None:
        if not self.config.enable_vcam:
            self._close_vcam()
            self._vcam_failed_spec = None
            return
        if VirtualCamera is None:
            with self._lock:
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
            vcam = VirtualCamera(**kwargs)
        except _BACKEND_ERRORS as exc:  # pragma: no cover - depends on OS virtual cam driver
            self._vcam = None
            self._vcam_size = None
            self._vcam_failed_spec = target_spec
            self._vcam_retry_at = now + self.VCAM_RETRY_SECONDS
            with self._lock:
                self.vcam_active = False
                self.vcam_device_name = ""
                self.vcam_error = str(exc)
            return
        self._vcam = vcam
        self._vcam_size = target_spec
        self._vcam_failed_spec = None
        self._vcam_retry_at = 0.0
        with self._lock:
            self.vcam_active = True
            self.vcam_device_name = getattr(vcam, "device", "Virtual Camera")
            self.vcam_error = ""

    def _close_vcam(self) -> None:
        vcam = self._vcam
        if vcam is not None:
            with contextlib.suppress(_BACKEND_ERRORS):
                vcam.close()
        self._vcam = None
        self._vcam_size = None
        with self._lock:
            self.vcam_active = False

    def _apply_transforms(self, frame_bgr: Any) -> Any:
        # Geometric transforms (rotation, flip, zoom/pan) come first, then
        # software auto-exposure / white-balance / focus (pipeline-owned state),
        # then color/sharpening/output framing + face-box remapping (pure).
        frame_bgr = transforms.apply_geometry(frame_bgr, self.settings)
        frame_bgr = self._apply_software_auto(frame_bgr)
        frame_bgr, self.latest_face_box = transforms.apply_adjustments(
            frame_bgr, self.settings, self._work_face_box
        )
        return frame_bgr

    def _draw_preview_face_box(self, frame_bgr: Any) -> Any:
        box = self.latest_face_box
        if box is None:
            return frame_bgr
        h, w = frame_bgr.shape[:2]
        if h <= 0 or w <= 0:
            return frame_bgr
        x, y, bw, bh = box
        x1 = round(x * w)
        y1 = round(y * h)
        x2 = round((x + bw) * w)
        y2 = round((y + bh) * h)
        thickness = max(2, round(min(w, h) * 0.006))
        color = (0, 255, 0)
        preview = frame_bgr.copy()
        cv2.rectangle(preview, (x1, y1), (x2, y2), color, thickness)
        return preview

    def _apply_style_overlays(self, frame_bgr: Any) -> Any:
        s = self.settings
        h, w = frame_bgr.shape[:2]
        if h <= 0 or w <= 0:
            return frame_bgr
        if s.denoise:
            frame_bgr = cv2.bilateralFilter(frame_bgr, 5, 40, 40)
        if s.privacy_blur:
            sigma = max(4.0, min(w, h) * 0.04)
            frame_bgr = cv2.GaussianBlur(frame_bgr, (0, 0), sigma)
        margin = max(8, round(min(w, h) * 0.025))
        if s.overlay_frame_border:
            thickness = max(1, round(min(w, h) * 0.004))
            color = (193, 227, 79)
            cv2.rectangle(
                frame_bgr,
                (margin, margin),
                (w - margin - 1, h - margin - 1),
                color,
                thickness,
            )
        if s.overlay_logo:
            radius = max(10, round(min(w, h) * 0.035))
            cx = w - margin - radius
            cy = margin + radius
            cv2.circle(frame_bgr, (cx, cy), radius, (15, 10, 8), -1)
            cv2.circle(
                frame_bgr, (cx, cy), radius, (193, 227, 79), max(1, radius // 10)
            )
            scale = max(0.35, radius / 36.0)
            (tw, th), _ = cv2.getTextSize("LK", cv2.FONT_HERSHEY_SIMPLEX, scale, 2)
            cv2.putText(
                frame_bgr,
                "LK",
                (cx - tw // 2, cy + th // 2),
                cv2.FONT_HERSHEY_SIMPLEX,
                scale,
                (193, 227, 79),
                2,
                cv2.LINE_AA,
            )
        if s.overlay_timestamp:
            stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            scale = max(0.4, min(1.0, w / 1400.0))
            thickness = max(1, round(scale * 2))
            (tw, th), baseline = cv2.getTextSize(
                stamp, cv2.FONT_HERSHEY_SIMPLEX, scale, thickness
            )
            x = margin
            y = margin + th + baseline
            cv2.putText(
                frame_bgr,
                stamp,
                (x + 1, y + 1),
                cv2.FONT_HERSHEY_SIMPLEX,
                scale,
                (0, 0, 0),
                thickness + 1,
                cv2.LINE_AA,
            )
            cv2.putText(
                frame_bgr,
                stamp,
                (x, y),
                cv2.FONT_HERSHEY_SIMPLEX,
                scale,
                (255, 255, 255),
                thickness,
                cv2.LINE_AA,
            )
        if s.overlay_lower_third:
            bar_h = max(34, round(h * 0.12))
            bar_w = min(w - 2 * margin, max(220, round(w * 0.42)))
            x1 = margin
            y2 = h - margin
            y1 = y2 - bar_h
            x2 = x1 + bar_w
            cv2.rectangle(frame_bgr, (x1, y1), (x2, y2), (15, 10, 8), -1)
            title_scale = max(0.45, min(1.1, w / 1100.0))
            sub_scale = max(0.35, title_scale * 0.75)
            cv2.putText(
                frame_bgr,
                "LKam",
                (x1 + margin // 2, y1 + bar_h // 2),
                cv2.FONT_HERSHEY_SIMPLEX,
                title_scale,
                (244, 247, 251),
                max(1, round(title_scale * 2)),
                cv2.LINE_AA,
            )
            cv2.putText(
                frame_bgr,
                "Camera feed",
                (x1 + margin // 2, y1 + bar_h - max(6, bar_h // 6)),
                cv2.FONT_HERSHEY_SIMPLEX,
                sub_scale,
                (196, 180, 170),
                1,
                cv2.LINE_AA,
            )
        return frame_bgr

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
        margin = max(10, round(min(w, h) * 0.025))
        scale = max(0.4, min(1.6, w / 1000.0))
        while True:
            thickness = max(1, round(scale * 2))
            shadow_offset = max(1, round(scale * 1.5))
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
            gap = max(2, round(scale * 6))
            text_w = max((m[0][0] for m in metrics), default=0)
            total_h = sum(m[0][1] + m[1] for m in metrics) + gap * (len(metrics) - 1)
            if scale <= 0.1 or (text_w <= max_w and total_h <= max_h):
                break
            scale *= 0.9
        pos = self.settings.overlay_position
        top = pos.startswith("top")
        bottom = pos.startswith("bottom")
        left = pos.endswith("left")
        right = pos.endswith("right")
        cursor_y = (
            padding
            if top
            else (h - padding - total_h if bottom else (h - total_h) // 2)
        )
        opacity = (
            max(0, min(100, int(getattr(self.settings, "overlay_opacity", 80)))) / 100.0
        )
        mask = np.zeros((h, w), dtype=np.uint8)
        for line, ((line_w, line_h), baseline) in zip(lines, metrics):
            if left:
                x = padding
            elif right:
                x = w - padding - line_w
            else:
                x = (w - line_w) // 2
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
            alpha = (shadow[shadow_idx].astype(np.float32) / 255.0 * 0.75 * opacity)[
                :, None
            ]
            frame_bgr[shadow_idx] = (
                frame_bgr[shadow_idx].astype(np.float32) * (1.0 - alpha)
            ).astype(np.uint8)
        fill_idx = mask > 0
        if np.any(fill_idx):
            alpha = (mask[fill_idx].astype(np.float32) / 255.0 * opacity)[:, None]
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
        frame_bgr = self._apply_style_overlays(frame_bgr)
        frame_bgr = self._apply_overlay(frame_bgr)
        h, w = frame_bgr.shape[:2]

        self._ensure_vcam(w, h, self.settings.fps)
        if self._vcam is not None:
            try:
                self._vcam.send(frame_bgr)
            except _BACKEND_ERRORS as exc:
                self._close_vcam()
                with self._lock:
                    self.vcam_error = str(exc)
                self._vcam_failed_spec = self._effective_vcam_spec(
                    w, h, self.settings.fps
                )
                self._vcam_retry_at = time.monotonic() + self.VCAM_RETRY_SECONDS

        if self.on_rgb_frame is not None:
            preview_frame = self._draw_preview_face_box(frame_bgr)
            frame_rgb = cv2.cvtColor(preview_frame, cv2.COLOR_BGR2RGB)
            self.on_rgb_frame(frame_rgb.tobytes(), w, h)

        if self.is_recording and self._recorder is not None:
            self._recorder.write(frame_bgr, (w, h))

        if not encode_preview:
            with self._lock:
                self.latest_frame_bgr = frame_bgr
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
            self.latest_frame_bgr = frame_bgr
            self.latest_jpeg = out_jpeg or None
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
            or s.overlay_timestamp
            or s.overlay_logo
            or s.overlay_frame_border
            or s.overlay_lower_third
            or s.privacy_blur
            or s.denoise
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
        with self._process_lock, self._lock:
            if self.is_recording and self.recording_path is not None:
                return self.recording_path
        size = (self.settings.width, self.settings.height)
        if self._recorder is None:
            self._recorder = Mp4Recorder()
        path = self._recorder.start(
            self.config.output_dir, size[0], size[1], self.settings.fps
        )
        with self._lock:
            self._recorder_size = size
            self.is_recording = self._recorder.is_recording
            self.recording_path = self._recorder.recording_path
            self.recording_started_at = self._recorder.recording_started_at
        return path

    def stop_recording(self) -> Path | None:
        """Stop an active recording and finalize the MP4 file."""
        with self._process_lock, self._lock:
            if not self.is_recording:
                return None
        finished_path = None
        if self._recorder is not None:
            finished_path = self._recorder.stop()
        with self._lock:
            self._recorder = None
            self._recorder_size = None
            self.is_recording = False
            self.recording_path = None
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
