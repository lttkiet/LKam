"""Local camera capture source (webcam, laptop camera, USB camera, capture card, or stream URL)."""

from __future__ import annotations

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
                actual_w = int(round(capture.get(cv2.CAP_PROP_FRAME_WIDTH)))
                actual_h = int(round(capture.get(cv2.CAP_PROP_FRAME_HEIGHT)))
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
                        measured = int(round((len(timestamps) - 1) / span))
                        if measured >= 1:
                            fps_values = [min(60, measured)]
            return {
                "resolutions": [[w, h] for w, h in sizes],
                "fps": fps_values,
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
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._capture: Any = None
        self._active = False
        self._source: CameraSource | None = None
        self._error = ""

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
    ) -> None:
        self.stop()
        if cv2 is None:
            raise RuntimeError("opencv-python is required for local camera capture")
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
                _camera_in_use.set()
            self._capture = capture
            self._source = source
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
                self.pipeline.process_bgr(frame)
        except Exception as exc:
            with self._lock:
                self._error = f"Local camera error: {exc}"
        finally:
            try:
                capture.release()
            except Exception:
                pass
            with _capture_open_lock:
                _camera_in_use.clear()
            with self._lock:
                if self._capture is capture:
                    self._capture = None
                self._active = False
                self._thread = None

    def stop(self) -> None:
        self._stop_event.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2.0)

    @property
    def active(self) -> bool:
        with self._lock:
            return self._active
