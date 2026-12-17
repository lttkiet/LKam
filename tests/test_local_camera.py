import time
import unittest
from types import SimpleNamespace
from typing import ClassVar
from unittest import mock

from src import local_camera
from src.local_camera import (
    LocalCameraSource,
    discover_local_cameras,
    parse_camera_source,
)


class _FakeCapture:
    instances: ClassVar[list] = []

    def __init__(self, source, *args):
        self.source = source
        self.opened = source == 0
        self.released = False
        self.settings = {}
        _FakeCapture.instances.append(self)

    def isOpened(self):
        return self.opened

    def set(self, prop, value):
        self.settings[prop] = value
        return True

    def read(self):
        if not self.opened:
            return False, None
        time.sleep(0.01)
        return True, "frame"

    def release(self):
        self.released = True
        self.opened = False


def _fake_cv2():
    return SimpleNamespace(
        VideoCapture=_FakeCapture,
        CAP_PROP_FRAME_WIDTH=3,
        CAP_PROP_FRAME_HEIGHT=4,
        CAP_PROP_FPS=5,
        CAP_PROP_AUTO_WB=17,
        CAP_PROP_AUTO_EXPOSURE=21,
        CAP_PROP_AUTOFOCUS=29,
        CAP_PROP_FOCUS=28,
        CAP_DSHOW=700,
        CAP_AVFOUNDATION=1200,
    )


class _RecordingPipeline:
    def __init__(self):
        self.frames = []

    def process_bgr(self, frame, encode_preview=True):
        self.frames.append(frame)
        return b""


class TestLocalCamera(unittest.TestCase):
    def setUp(self):
        _FakeCapture.instances = []

    def test_parse_camera_source(self):
        self.assertEqual(parse_camera_source(" 2 "), 2)
        self.assertEqual(parse_camera_source("/dev/video0"), "/dev/video0")
        self.assertEqual(
            parse_camera_source("rtsp://host/stream"), "rtsp://host/stream"
        )

    def test_discover_local_cameras(self):
        with mock.patch.object(local_camera, "cv2", _fake_cv2()):
            devices = discover_local_cameras(max_devices=2)
        self.assertEqual(devices, [{"source": 0, "label": "Camera 0"}])
        self.assertTrue(all(cap.released for cap in _FakeCapture.instances))

    def test_start_read_and_stop(self):
        pipeline = _RecordingPipeline()
        source = LocalCameraSource(pipeline)
        with mock.patch.object(local_camera, "cv2", _fake_cv2()):
            source.start(0, width=640, height=480, fps=30)
            deadline = time.monotonic() + 2.0
            while len(pipeline.frames) < 2 and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(source.active)
            self.assertGreaterEqual(len(pipeline.frames), 2)
            source.stop()
        self.assertFalse(source.active)
        self.assertTrue(_FakeCapture.instances[0].released)

    def test_software_focus_command_sets_capture_focus(self):
        pipeline = _RecordingPipeline()
        source = LocalCameraSource(pipeline)
        with mock.patch.object(local_camera, "cv2", _fake_cv2()):
            source.start(0, settings={"focus_mode": "software_auto"})
            try:
                capture = _FakeCapture.instances[0]
                source.apply_focus_command(100.0)
                deadline = time.monotonic() + 2.0
                while capture.settings.get(28) != 255.0 and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assertEqual(capture.settings.get(28), 255.0)
            finally:
                source.stop()

    def test_open_failure_raises_and_records_error(self):
        source = LocalCameraSource(_RecordingPipeline())
        with (
            mock.patch.object(local_camera, "cv2", _fake_cv2()),
            self.assertRaises(RuntimeError),
        ):
            source.start(99)
        status = source.status()
        self.assertFalse(status["active"])
        self.assertIn("Could not open camera source", status["error"])


if __name__ == "__main__":
    unittest.main()
