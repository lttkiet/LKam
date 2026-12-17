"""Output sinks for the frame pipeline: virtual camera and MP4 recorder.

These handle all external device I/O (pyvirtualcam, cv2.VideoWriter) and own
the lifecycle state of each sink. The pipeline calls them while holding its
lock; the sinks themselves are deliberately stateless about threading so the
pipeline remains the single synchronization point.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import time
from pathlib import Path
from typing import Any

from .config import AppConfig

try:
    import cv2  # type: ignore
except ImportError:  # pragma: no cover - handled gracefully at runtime
    cv2 = None

try:
    import pyvirtualcam  # type: ignore
except ImportError:  # pragma: no cover - handled gracefully at runtime
    pyvirtualcam = None

_SINK_ERRORS: tuple[type[Exception], ...] = (
    AttributeError,
    OSError,
    RuntimeError,
    TypeError,
    ValueError,
)
if cv2 is not None and hasattr(cv2, "error"):
    _SINK_ERRORS = (*_SINK_ERRORS, cv2.error)


class VCamSink:
    """pyvirtualcam virtual webcam output with failure backoff/retry."""

    RETRY_SECONDS = 5.0

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self._vcam: Any = None
        self._vcam_size: tuple[int, int, int] | None = None
        self._vcam_failed_spec: tuple[int, int, int] | None = None
        self._vcam_retry_at: float = 0.0
        self.vcam_active: bool = False
        self.vcam_device_name: str = ""
        self.vcam_error: str = ""

    def ensure(self, width: int, height: int, fps: int) -> None:
        """(Re)open the virtual camera for ``(width, height, fps)`` if needed."""
        if not self.config.enable_vcam:
            self.close()
            self._vcam_failed_spec = None
            return
        if pyvirtualcam is None:
            self.vcam_active = False
            self.vcam_error = "pyvirtualcam is not installed"
            return

        target_spec = (width, height, fps)
        if self._vcam is not None and self._vcam_size == target_spec:
            return

        if self._vcam is not None:
            self.close()
        now = time.monotonic()
        if self._vcam_failed_spec == target_spec and now < self._vcam_retry_at:
            return

        kwargs: dict[str, Any] = {
            "width": width,
            "height": height,
            "fps": fps,
            "fmt": pyvirtualcam.PixelFormat.RGB,
        }
        if self.config.vcam_device:
            kwargs["device"] = self.config.vcam_device

        try:
            self._vcam = pyvirtualcam.Camera(**kwargs)
            self._vcam_size = target_spec
            self._vcam_failed_spec = None
            self._vcam_retry_at = 0.0
            self.vcam_active = True
            self.vcam_device_name = getattr(self._vcam, "device", "Virtual Camera")
            self.vcam_error = ""
        except _SINK_ERRORS:  # pragma: no cover - depends on OS virtual cam driver
            self._vcam = None
            self._vcam_size = None
            self.vcam_active = False
            self.vcam_device_name = ""
            self.vcam_error = "virtual camera unavailable"
            self._vcam_failed_spec = target_spec
            self._vcam_retry_at = now + self.RETRY_SECONDS

    def send(self, frame_rgb: Any, size: tuple[int, int], fps: int) -> None:
        """Send an RGB frame to the virtual camera.

        On failure the camera is closed, the error is recorded, and retries
        for the same spec back off for :attr:`RETRY_SECONDS`.
        """
        if self._vcam is None:
            return
        try:
            self._vcam.send(frame_rgb)
        except _SINK_ERRORS as exc:  # pragma: no cover - driver-dependent
            self.vcam_error = str(exc)
            self.close()
            self._vcam_failed_spec = (*size, fps)
            self._vcam_retry_at = time.monotonic() + self.RETRY_SECONDS

    def close(self) -> None:
        if self._vcam is not None:
            with contextlib.suppress(_SINK_ERRORS):
                self._vcam.close()
        self._vcam = None
        self._vcam_size = None
        self.vcam_active = False


class Mp4Recorder:
    """MP4 video recording sink around cv2.VideoWriter."""

    def __init__(self) -> None:
        self._recorder: Any = None
        self._recorder_size: tuple[int, int] | None = None
        self.is_recording: bool = False
        self.recording_path: Path | None = None
        self.recording_started_at: float | None = None

    def start(self, output_dir: Path, width: int, height: int, fps: int) -> Path:
        """Start recording to a new MP4 in ``output_dir``; return its path."""
        if cv2 is None:
            raise RuntimeError("opencv-python is required for recording")
        if self.is_recording and self.recording_path is not None:
            return self.recording_path
        output_dir.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        path = output_dir / f"recording_{stamp}.mp4"
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        size = (width, height)
        writer = cv2.VideoWriter(str(path), fourcc, float(fps), size)
        if not writer.isOpened():
            raise RuntimeError(f"Failed to open video writer for {path}")
        self._recorder = writer
        self._recorder_size = size
        self.is_recording = True
        self.recording_path = path
        self.recording_started_at = time.monotonic()
        return path

    def write(self, frame_bgr: Any, size: tuple[int, int]) -> None:
        """Write one frame, resizing to the recorder size when needed."""
        if self._recorder is None:
            return
        rec_frame = frame_bgr
        if self._recorder_size and size != self._recorder_size:
            rec_frame = cv2.resize(frame_bgr, self._recorder_size)
        self._recorder.write(rec_frame)

    def stop(self) -> Path | None:
        """Stop an active recording and finalize the MP4 file."""
        if not self.is_recording:
            return None
        if self._recorder is not None:
            with contextlib.suppress(_SINK_ERRORS):
                self._recorder.release()
        finished_path = self.recording_path
        self._recorder = None
        self._recorder_size = None
        self.is_recording = False
        self.recording_started_at = None
        return finished_path
