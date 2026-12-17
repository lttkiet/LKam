import unittest
from types import SimpleNamespace
from unittest import mock

from src import face_detector as detector_module


class TestFaceDetector(unittest.TestCase):
    def setUp(self):
        detector_module.gpu_face_backend.cache_clear()
        detector_module.face_detection_available.cache_clear()

    def tearDown(self):
        detector_module.gpu_face_backend.cache_clear()
        detector_module.face_detection_available.cache_clear()

    def test_unavailable_without_gpu(self):
        fake_cv2 = SimpleNamespace(
            cuda=SimpleNamespace(getCudaEnabledDeviceCount=lambda: 0),
            ocl=SimpleNamespace(haveOpenCL=lambda: False),
        )
        with mock.patch.object(detector_module, "cv2", fake_cv2):
            self.assertIsNone(detector_module.gpu_face_backend())
            self.assertFalse(detector_module.face_detection_available())

    def test_opencl_gpu_backend_is_detected(self):
        fake_device = SimpleNamespace(type=lambda: 4)
        fake_ocl = SimpleNamespace(
            haveOpenCL=lambda: True,
            Device=SimpleNamespace(getDefault=lambda: fake_device),
            Device_TYPE_GPU=4,
            setUseOpenCL=lambda _value: None,
        )
        fake_cv2 = SimpleNamespace(
            cuda=SimpleNamespace(getCudaEnabledDeviceCount=lambda: 0),
            ocl=fake_ocl,
            dnn=SimpleNamespace(
                DNN_BACKEND_OPENCV=3,
                DNN_TARGET_OPENCL=1,
            ),
        )
        with mock.patch.object(detector_module, "cv2", fake_cv2):
            self.assertEqual(detector_module.gpu_face_backend(), (3, 1))
            self.assertTrue(detector_module.face_detection_available())

    def test_detector_requires_gpu(self):
        with (
            mock.patch.object(detector_module, "gpu_face_backend", return_value=None),
            self.assertRaises(RuntimeError),
        ):
            detector_module.ScrfdFaceDetector()


if __name__ == "__main__":
    unittest.main()
