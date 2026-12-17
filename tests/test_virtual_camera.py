import os
import struct
import sys
import time
import unittest
from unittest import mock

from src import virtual_camera as vc


class TestVirtualCameraSpec(unittest.TestCase):
    def test_output_spec_respects_platform(self):
        spec = vc.VirtualCamera.output_spec(640, 480, 15)
        if sys.platform == "win32":
            self.assertEqual(spec, (vc.VCAM_WIDTH, vc.VCAM_HEIGHT, vc.VCAM_FPS))
        elif sys.platform.startswith("linux"):
            self.assertEqual(spec, (640, 480, 15))
        else:
            self.assertEqual(spec, (640, 480, 15))


@unittest.skipUnless(sys.platform == "win32", "Windows native virtual camera test")
class TestVirtualCameraPipe(unittest.TestCase):
    def test_frames_are_written_to_named_pipe(self):
        if vc.cv2 is None or vc.np is None:
            self.skipTest("opencv not available")
        test_pipe = rf"\\.\pipe\lkam_vcam_frames_test_{os.getpid()}"
        with (
            mock.patch.object(vc, "PIPE_NAME", test_pipe),
            mock.patch.object(
                vc.WindowsNativeVirtualCamera,
                "_load_and_start_camera",
                lambda self: None,
            ),
        ):
            camera = vc.WindowsNativeVirtualCamera(640, 480, 30)
            try:
                fd = None
                deadline = time.monotonic() + 2.0
                while time.monotonic() < deadline and fd is None:
                    try:
                        fd = os.open(
                            test_pipe, os.O_RDONLY | getattr(os, "O_BINARY", 0)
                        )
                    except OSError:
                        time.sleep(0.02)
                self.assertIsNotNone(fd, "pipe server did not accept connection")
                try:
                    frame = vc.np.zeros((480, 640, 3), dtype=vc.np.uint8)
                    frame[:, :, 0] = 255
                    camera.send(frame)
                    header = os.read(fd, 16)
                    width, height, fps, _ = struct.unpack("<IIII", header)
                    self.assertEqual(
                        (width, height, fps),
                        (vc.VCAM_WIDTH, vc.VCAM_HEIGHT, vc.VCAM_FPS),
                    )
                    need = vc.VCAM_WIDTH * vc.VCAM_HEIGHT * 4
                    payload = b""
                    while len(payload) < need:
                        chunk = os.read(fd, need - len(payload))
                        if not chunk:
                            break
                        payload += chunk
                    self.assertEqual(len(payload), need)
                    self.assertEqual(list(payload[:4]), [255, 0, 0, 255])
                finally:
                    if fd is not None:
                        os.close(fd)
            finally:
                camera.close()

    def test_failed_start_stops_dll(self):
        fake_dll = mock.MagicMock()
        fake_dll.LkamVCamStart.return_value = -2147467259
        with (
            mock.patch.object(vc, "_find_vcam_dll", return_value=mock.MagicMock()),
            mock.patch.object(vc.ctypes, "WinDLL", return_value=fake_dll),
            self.assertRaises(vc.VirtualCameraError),
        ):
            vc.WindowsNativeVirtualCamera(640, 480, 30)
        fake_dll.LkamVCamStop.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
