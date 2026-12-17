"""Local camera capture source (webcam, laptop camera, USB camera, capture card, or stream URL)."""

from __future__ import annotations

import contextlib
import os
import sys
import threading
import time
from typing import Any

from .pipeline import FramePipeline

try:
    import cv2  # type: ignore
except ImportError:  # pragma: no cover
    cv2 = None

_CAPTURE_ERRORS: tuple[type[Exception], ...] = (
    AttributeError,
    OSError,
    RuntimeError,
    TypeError,
    ValueError,
)
if cv2 is not None and hasattr(cv2, "error"):
    _CAPTURE_ERRORS = (*_CAPTURE_ERRORS, cv2.error)

CameraSource = int | str
_capture_open_lock = threading.Lock()
_camera_in_use = threading.Event()


def parse_camera_source(value: str) -> CameraSource:
    text = value.strip()
    if text.isdigit():
        return int(text)
    return text


def _open_capture(source: CameraSource) -> Any:
    if cv2 is None:
        return None
    if isinstance(source, int) and os.name == "nt" and hasattr(cv2, "CAP_DSHOW"):
        return cv2.VideoCapture(source, cv2.CAP_DSHOW)
    if (
        isinstance(source, int)
        and sys.platform == "darwin"
        and hasattr(cv2, "CAP_AVFOUNDATION")
    ):
        return cv2.VideoCapture(source, cv2.CAP_AVFOUNDATION)
    return cv2.VideoCapture(source)


_PROBE_SIZES: tuple[tuple[int, int], ...] = (
    (640, 360),
    (640, 480),
    (854, 480),
    (800, 600),
    (1024, 768),
    (1280, 720),
    (1280, 960),
    (1600, 900),
    (1920, 1080),
)


def _probe_manual_controls(capture: Any) -> dict:
    manual = {
        "exposure": {"supported": False, "min": 0.0, "max": 0.0},
        "balance": {"supported": False, "min": 2800.0, "max": 6500.0},
        "focus": {"supported": False, "min": 0.0, "max": 255.0},
    }
    if cv2 is None or capture is None:
        return manual
    exp_auto_prop = getattr(cv2, "CAP_PROP_AUTO_EXPOSURE", None)
    exp_prop = getattr(cv2, "CAP_PROP_EXPOSURE", None)
    with contextlib.suppress(_CAPTURE_ERRORS):
        if exp_auto_prop is not None and exp_prop is not None:
            capture.set(exp_auto_prop, 0.25 if os.name == "nt" else 1.0)
            valid: list[float] = []
            for value in (-14, -12, -10, -8, -6, -4, -2, -1):
                if capture.set(exp_prop, value):
                    got = capture.get(exp_prop)
                    if got >= -100 and abs(got - value) <= max(1.0, abs(value) * 0.1):
                        valid.append(float(value))
            if valid:
                manual["exposure"] = {
                    "supported": True,
                    "min": min(valid),
                    "max": max(valid),
                }
            capture.set(exp_auto_prop, 0.75 if os.name == "nt" else 3.0)
    wb_auto_prop = getattr(cv2, "CAP_PROP_AUTO_WB", None)
    wb_temp_prop = getattr(cv2, "CAP_PROP_WB_TEMPERATURE", None)
    with contextlib.suppress(_CAPTURE_ERRORS):
        if wb_auto_prop is not None and wb_temp_prop is not None:
            capture.set(wb_auto_prop, 0)
            valid_temps: list[float] = []
            for temp in (2500, 3000, 4000, 5000, 6500, 7500):
                if capture.set(wb_temp_prop, temp) and capture.get(wb_temp_prop) >= 0:
                    valid_temps.append(float(temp))
            if len(valid_temps) >= 2:
                manual["balance"] = {
                    "supported": True,
                    "min": min(valid_temps),
                    "max": max(valid_temps),
                }
            capture.set(wb_auto_prop, 1)
    focus_prop = getattr(cv2, "CAP_PROP_FOCUS", None)
    with contextlib.suppress(_CAPTURE_ERRORS):
        if focus_prop is not None:
            valid_focus: list[float] = []
            for value in (0, 50, 100, 200):
                if capture.set(focus_prop, value) and capture.get(focus_prop) >= 0:
                    valid_focus.append(float(value))
            if valid_focus:
                manual["focus"] = {
                    "supported": True,
                    "min": min(valid_focus),
                    "max": max(valid_focus),
                }
    return manual


def probe_camera_capabilities(source: CameraSource) -> dict:
    """Probe a local camera for resolutions it actually negotiates and its measured FPS."""
    if cv2 is None:
        return {"resolutions": [], "fps": []}
    with _capture_open_lock:
        if _camera_in_use.is_set():
            return {"resolutions": [], "fps": []}
        capture = _open_capture(source)
        if capture is None:
            return {"resolutions": [], "fps": []}
        try:
            if not capture.isOpened():
                return {"resolutions": [], "fps": []}
            sizes: list[tuple[int, int]] = []
            for target_w, target_h in _PROBE_SIZES:
                capture.set(cv2.CAP_PROP_FRAME_WIDTH, target_w)
                capture.set(cv2.CAP_PROP_FRAME_HEIGHT, target_h)
                actual_w = round(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
                actual_h = round(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
                if (
                    actual_w >= 160
                    and actual_h >= 120
                    and actual_w % 2 == 0
                    and actual_h % 2 == 0
                    and (actual_w, actual_h) not in sizes
                ):
                    sizes.append((actual_w, actual_h))
            sizes.sort(key=lambda size: size[0] * size[1])
            fps_values: list[int] = []
            if sizes:
                chosen = sizes[0]
                capture.set(cv2.CAP_PROP_FRAME_WIDTH, chosen[0])
                capture.set(cv2.CAP_PROP_FRAME_HEIGHT, chosen[1])
                timestamps: list[float] = []
                start = time.monotonic()
                while time.monotonic() - start < 0.7:
                    ok, _frame = capture.read()
                    if not ok:
                        break
                    timestamps.append(time.monotonic())
                    if len(timestamps) >= 2 and timestamps[-1] - timestamps[0] >= 0.25:
                        break
                if len(timestamps) >= 2:
                    span = timestamps[-1] - timestamps[0]
                    if span > 0:
                        measured = round((len(timestamps) - 1) / span)
                        if measured >= 1:
                            fps_values = [min(60, measured)]
            auto_controls = {
                "auto_white_balance": False,
                "auto_exposure": False,
                "auto_focus": False,
            }
            with contextlib.suppress(_CAPTURE_ERRORS):
                wb_prop = getattr(cv2, "CAP_PROP_AUTO_WB", None)
                if wb_prop is not None:
                    original = capture.get(wb_prop)
                    test_value = 0 if original > 0.5 else 1
                    if capture.set(wb_prop, test_value) and capture.get(wb_prop) >= 0:
                        auto_controls["auto_white_balance"] = True
                    capture.set(wb_prop, original if original >= 0 else 1)
            with contextlib.suppress(_CAPTURE_ERRORS):
                exp_prop = getattr(cv2, "CAP_PROP_AUTO_EXPOSURE", None)
                if exp_prop is not None:
                    auto_value = 0.75 if os.name == "nt" else 3.0
                    manual_value = 0.25 if os.name == "nt" else 1.0
                    ok_auto = bool(capture.set(exp_prop, auto_value))
                    ok_manual = bool(capture.set(exp_prop, manual_value))
                    auto_controls["auto_exposure"] = ok_auto and ok_manual
                    capture.set(exp_prop, auto_value)
            with contextlib.suppress(_CAPTURE_ERRORS):
                focus_prop = getattr(cv2, "CAP_PROP_AUTOFOCUS", None)
                if focus_prop is not None:
                    ok_off = bool(capture.set(focus_prop, 0))
                    ok_on = bool(capture.set(focus_prop, 1))
                    auto_controls["auto_focus"] = (
                        ok_off and ok_on and capture.get(focus_prop) >= 0
                    )
                    capture.set(focus_prop, 1)
            return {
                "resolutions": [[w, h] for w, h in sizes],
                "fps": fps_values,
                "auto_controls": auto_controls,
                "manual_controls": _probe_manual_controls(capture),
            }
        finally:
            capture.release()


def discover_local_cameras(max_devices: int = 5) -> list[dict]:
    """Probe local camera indices and return `{"source", "label"}` entries."""
    if cv2 is None:
        return []
    devices: list[dict] = []
    for index in range(max_devices):
        with _capture_open_lock:
            if _camera_in_use.is_set():
                break
            capture = _open_capture(index)
            if capture is None:
                continue
            try:
                if capture.isOpened():
                    devices.append({"source": index, "label": f"Camera {index}"})
            finally:
                capture.release()
    return devices


class LocalCameraSource:
    """Reads frames from a local camera or stream and feeds the shared pipeline."""

    MAX_READ_FAILURES = 30

    def __init__(self, pipeline: FramePipeline) -> None:
        self.pipeline = pipeline
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._capture: Any = None
        self._active = False
        self._source: CameraSource | None = None
        self._error = ""
        self._control_state: tuple | None = None
        self._focus_command: float | None = None
        self._manual_ranges: dict = {
            "exposure": (0.0, 0.0),
            "balance": (2800.0, 6500.0),
            "focus": (0.0, 255.0),
        }

    def set_manual_ranges(self, manual_controls: dict) -> None:
        with self._lock:
            for key in ("exposure", "balance", "focus"):
                item = manual_controls.get(key) or {}
                if item.get("supported") and "min" in item and "max" in item:
                    lo = float(item["min"])
                    hi = float(item["max"])
                    if hi > lo:
                        self._manual_ranges[key] = (lo, hi)

    @staticmethod
    def _map_range(
        value: float, value_lo: float, value_hi: float, lo: float, hi: float
    ) -> float:
        ratio = max(0.0, min(1.0, (value - value_lo) / (value_hi - value_lo)))
        return lo + ratio * (hi - lo)

    def _set_capture_controls(self, capture: Any, settings: dict) -> None:
        if cv2 is None or capture is None:
            return
        with self._lock:
            ranges = dict(self._manual_ranges)
        exposure_mode = settings.get("exposure_mode", "hardware_auto")
        exposure_value = int(settings.get("exposure_value", 50))
        balance_mode = settings.get("balance_mode", "hardware_auto")
        balance_temp = int(settings.get("balance_temperature", 5000))
        focus_mode = settings.get("focus_mode", "hardware_auto")
        focus_value = int(settings.get("focus_value", 50))
        with contextlib.suppress(_CAPTURE_ERRORS):
            exp_prop = getattr(cv2, "CAP_PROP_AUTO_EXPOSURE", None)
            if exp_prop is not None:
                auto_value = 0.75 if os.name == "nt" else 3.0
                manual_value = 0.25 if os.name == "nt" else 1.0
                if exposure_mode == "hardware_auto":
                    capture.set(exp_prop, auto_value)
                else:
                    capture.set(exp_prop, manual_value)
                    if exposure_mode == "manual":
                        exp_prop_value = getattr(cv2, "CAP_PROP_EXPOSURE", None)
                        if exp_prop_value is not None:
                            lo, hi = ranges["exposure"]
                            if hi <= lo:
                                lo, hi = -12.0, -1.0
                            mapped = self._map_range(exposure_value, 0, 100, lo, hi)
                            capture.set(exp_prop_value, mapped)
        with contextlib.suppress(_CAPTURE_ERRORS):
            wb_prop = getattr(cv2, "CAP_PROP_AUTO_WB", None)
            if wb_prop is not None:
                if balance_mode == "hardware_auto":
                    capture.set(wb_prop, 1)
                else:
                    capture.set(wb_prop, 0)
                    if balance_mode == "manual":
                        wb_temp_prop = getattr(cv2, "CAP_PROP_WB_TEMPERATURE", None)
                        if wb_temp_prop is not None:
                            lo, hi = ranges["balance"]
                            temp = max(lo, min(hi, float(balance_temp)))
                            capture.set(wb_temp_prop, temp)
        with contextlib.suppress(_CAPTURE_ERRORS):
            focus_prop = getattr(cv2, "CAP_PROP_AUTOFOCUS", None)
            if focus_prop is not None:
                if focus_mode == "hardware_auto":
                    capture.set(focus_prop, 1)
                else:
                    capture.set(focus_prop, 0)
                    if focus_mode == "manual":
                        focus_value_prop = getattr(cv2, "CAP_PROP_FOCUS", None)
                        if focus_value_prop is not None:
                            lo, hi = ranges["focus"]
                            target = self._map_range(focus_value, 0, 100, lo, hi)
                            capture.set(focus_value_prop, target)

    @staticmethod
    def _control_signature(settings: dict) -> tuple:
        return (
            settings.get("exposure_mode", "hardware_auto"),
            settings.get("exposure_value", 50),
            settings.get("balance_mode", "hardware_auto"),
            settings.get("balance_temperature", 5000),
            settings.get("focus_mode", "hardware_auto"),
            settings.get("focus_value", 50),
        )

    def apply_controls(self, settings: dict) -> None:
        state = self._control_signature(settings)
        with self._lock:
            if settings.get("focus_mode") != "software_auto":
                self._focus_command = None
            if state == self._control_state:
                return
            capture = self._capture
            if capture is None:
                return
            self._control_state = state
        self._set_capture_controls(capture, settings)

    def apply_focus_command(self, position: float) -> None:
        with self._lock:
            self._focus_command = max(0.0, min(100.0, float(position)))

    def _apply_pending_focus(self, capture: Any) -> None:
        with self._lock:
            command = self._focus_command
            self._focus_command = None
            ranges = dict(self._manual_ranges)
        if command is None or cv2 is None or capture is None:
            return
        focus_prop = getattr(cv2, "CAP_PROP_FOCUS", None)
        if focus_prop is None:
            return
        with contextlib.suppress(_CAPTURE_ERRORS):
            lo, hi = ranges["focus"]
            capture.set(focus_prop, self._map_range(command, 0, 100, lo, hi))

    def status(self) -> dict:
        with self._lock:
            return {
                "active": self._active,
                "source": self._source,
                "error": self._error,
            }

    def start(
        self,
        source: CameraSource,
        width: int = 0,
        height: int = 0,
        fps: int = 0,
        settings: dict | None = None,
    ) -> None:
        self.stop()
        if cv2 is None:
            raise RuntimeError("opencv-python is required for local camera capture")
        control_settings = dict(settings or {})
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                raise RuntimeError("Previous local camera is still shutting down")
            with _capture_open_lock:
                if _camera_in_use.is_set():
                    self._error = "A local camera is already in use"
                    raise RuntimeError(self._error)
                capture = _open_capture(source)
                if capture is None or not capture.isOpened():
                    if capture is not None:
                        capture.release()
                    self._error = f"Could not open camera source: {source}"
                    raise RuntimeError(self._error)
                if width > 0:
                    capture.set(cv2.CAP_PROP_FRAME_WIDTH, width)
                if height > 0:
                    capture.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
                if fps > 0:
                    capture.set(cv2.CAP_PROP_FPS, fps)
                self._set_capture_controls(capture, control_settings)
                _camera_in_use.set()
            self._capture = capture
            self._source = source
            self._control_state = self._control_signature(control_settings)
            self._focus_command = None
            self._error = ""
            self._active = True
            self._stop_event.clear()
            thread = threading.Thread(
                target=self._loop,
                args=(capture, source),
                name="LocalCamera",
                daemon=True,
            )
            self._thread = thread
        thread.start()

    def _loop(self, capture: Any, source: CameraSource) -> None:
        failures = 0
        try:
            while not self._stop_event.is_set():
                self._apply_pending_focus(capture)
                ok, frame = capture.read()
                if self._stop_event.is_set():
                    break
                if not ok or frame is None:
                    failures += 1
                    if failures >= self.MAX_READ_FAILURES:
                        with self._lock:
                            self._error = (
                                f"Camera source stopped delivering frames: {source}"
                            )
                        break
                    time.sleep(0.03)
                    continue
                failures = 0
                self.pipeline.process_bgr(frame, encode_preview=False)
        except _CAPTURE_ERRORS as exc:
            with self._lock:
                self._error = f"Local camera error: {exc}"
        finally:
            with contextlib.suppress(_CAPTURE_ERRORS):
                capture.release()
            with _capture_open_lock:
                _camera_in_use.clear()
            with self._lock:
                if self._capture is capture:
                    self._capture = None
                self._active = False
                self._thread = None

    def stop(self) -> None:
        self._stop_event.set()
        with self._lock:
            self._focus_command = None
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2.0)

    @property
    def active(self) -> bool:
        with self._lock:
            return self._active
