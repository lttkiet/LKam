"""GPU-accelerated SCRFD face detector for software focus."""

from __future__ import annotations

import contextlib
import math
from functools import lru_cache
from pathlib import Path
from typing import Any

try:
    import cv2  # type: ignore
    import numpy as np  # type: ignore
except ImportError:  # pragma: no cover - handled gracefully at runtime
    cv2 = None
    np = None

FACE_MODEL_PATH = Path(__file__).resolve().parent / "models" / "scrfd_10g_bnkps.onnx"
_BACKEND_ERRORS: tuple[type[Exception], ...] = (
    AttributeError,
    OSError,
    RuntimeError,
    TypeError,
    ValueError,
)
if cv2 is not None and hasattr(cv2, "error"):
    _BACKEND_ERRORS = (*_BACKEND_ERRORS, cv2.error)


@lru_cache(maxsize=1)
def gpu_face_backend() -> tuple[int, int] | None:
    if cv2 is None:
        return None
    cuda = getattr(cv2, "cuda", None)
    if cuda is not None:
        with contextlib.suppress(_BACKEND_ERRORS):
            if cuda.getCudaEnabledDeviceCount() > 0:
                return (cv2.dnn.DNN_BACKEND_CUDA, cv2.dnn.DNN_TARGET_CUDA)
    ocl = getattr(cv2, "ocl", None)
    if ocl is not None:
        with contextlib.suppress(_BACKEND_ERRORS):
            if ocl.haveOpenCL():
                device = ocl.Device.getDefault()
                gpu_type = getattr(ocl, "Device_TYPE_GPU", 4)
                if device is not None and (int(device.type()) & int(gpu_type)):
                    ocl.setUseOpenCL(True)
                    return (
                        cv2.dnn.DNN_BACKEND_OPENCV,
                        cv2.dnn.DNN_TARGET_OPENCL,
                    )
    return None


@lru_cache(maxsize=1)
def face_detection_available() -> bool:
    return gpu_face_backend() is not None and FACE_MODEL_PATH.is_file()


class ScrfdFaceDetector:
    """Runs SCRFD 10G on the GPU and returns the largest (closest) face box."""

    INPUT_SIZE = 256
    SCORE_THRESHOLD = 0.5
    NMS_THRESHOLD = 0.4
    NUM_ANCHORS = 2

    def __init__(self) -> None:
        if cv2 is None or np is None:
            raise RuntimeError("OpenCV and NumPy are required for face detection")
        backend = gpu_face_backend()
        if backend is None:
            raise RuntimeError("No supported GPU is available for face detection")
        if not FACE_MODEL_PATH.is_file():
            raise RuntimeError(f"Face detection model not found: {FACE_MODEL_PATH}")
        net = cv2.dnn.readNetFromONNX(str(FACE_MODEL_PATH))
        net.setPreferableBackend(int(backend[0]))
        net.setPreferableTarget(int(backend[1]))
        self._net = net
        self._output_names = net.getUnconnectedOutLayersNames()

    def _decode_outputs(
        self,
        outputs: list[Any],
        det_scale: float,
        original_width: int,
        original_height: int,
    ) -> tuple[float, float, float, float] | None:
        score_outputs = []
        bbox_outputs = []
        for output in outputs:
            if output.ndim != 2:
                continue
            if output.shape[1] == 1:
                score_outputs.append(output)
            elif output.shape[1] == 4:
                bbox_outputs.append(output)
        boxes: list[list[float]] = []
        scores: list[float] = []
        size = float(self.INPUT_SIZE)
        for score_output, bbox_output in zip(score_outputs, bbox_outputs):
            anchor_count = score_output.shape[0]
            feat = round(math.sqrt(anchor_count / self.NUM_ANCHORS))
            if feat <= 0:
                continue
            stride = size / feat
            scores_flat = score_output.reshape(-1)
            selected = np.where(scores_flat > self.SCORE_THRESHOLD)[0]
            if len(selected) == 0:
                continue
            centers = np.stack(np.mgrid[:feat, :feat][::-1], axis=-1).astype(np.float32)
            centers = (centers * stride).reshape((-1, 2))
            centers = np.stack([centers] * self.NUM_ANCHORS, axis=1).reshape((-1, 2))
            preds = bbox_output.reshape(-1, 4)[selected] * stride
            cx = centers[selected, 0]
            cy = centers[selected, 1]
            x1 = (cx - preds[:, 0]) / det_scale
            y1 = (cy - preds[:, 1]) / det_scale
            x2 = (cx + preds[:, 2]) / det_scale
            y2 = (cy + preds[:, 3]) / det_scale
            for index in range(len(selected)):
                bx1 = max(0.0, min(float(original_width), float(x1[index])))
                by1 = max(0.0, min(float(original_height), float(y1[index])))
                bx2 = max(0.0, min(float(original_width), float(x2[index])))
                by2 = max(0.0, min(float(original_height), float(y2[index])))
                if bx2 <= bx1 or by2 <= by1:
                    continue
                boxes.append([bx1, by1, bx2 - bx1, by2 - by1])
                scores.append(float(scores_flat[selected[index]]))
        if not boxes:
            return None
        if len(boxes) > 1:
            indices = cv2.dnn.NMSBoxes(
                boxes, scores, self.SCORE_THRESHOLD, self.NMS_THRESHOLD
            )
            if indices is None:
                return None
            selected_indices = np.array(indices).reshape(-1).tolist()
        else:
            selected_indices = [0]
        best: tuple[float, float, float, float] | None = None
        best_area = 0.0
        for index in selected_indices:
            bx, by, bw, bh = boxes[index]
            area = bw * bh
            if area > best_area:
                best_area = area
                best = (
                    bx / original_width,
                    by / original_height,
                    bw / original_width,
                    bh / original_height,
                )
        return best

    def detect_closest(
        self, frame_bgr: Any
    ) -> tuple[float, float, float, float] | None:
        height, width = frame_bgr.shape[:2]
        if height <= 0 or width <= 0:
            return None
        size = self.INPUT_SIZE
        ratio = float(height) / float(width)
        if ratio > 1.0:
            new_h = size
            new_w = max(1, round(size / ratio))
        else:
            new_w = size
            new_h = max(1, round(size * ratio))
        det_scale = float(new_h) / float(height)
        resized = cv2.resize(frame_bgr, (new_w, new_h), interpolation=cv2.INTER_AREA)
        canvas = np.zeros((size, size, 3), dtype=np.uint8)
        canvas[:new_h, :new_w] = resized
        blob = cv2.dnn.blobFromImage(
            canvas,
            1.0 / 128.0,
            (size, size),
            (127.5, 127.5, 127.5),
            swapRB=True,
        )
        self._net.setInput(blob)
        outputs = self._net.forward(self._output_names)
        return self._decode_outputs(outputs, det_scale, width, height)
