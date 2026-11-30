"""ONNX Runtime pothole detection model wrapper."""
import logging
import os
import threading

import cv2
import numpy as np
import onnxruntime as ort

from backend.exceptions import ModelOutputError
from backend.vision.image import letterbox_image

logger = logging.getLogger(__name__)


class PotholeDetector:
    """Runs YOLO-style ONNX pothole inference and NMS post-processing."""

    def __init__(
        self,
        model_path: str,
        img_size: int = 640,
        nms_iou: float = 0.45,
        max_concurrent: int = 2,
    ):
        if not os.path.isfile(model_path):
            raise FileNotFoundError(f"ONNX model not found at: {model_path}")

        self.model_path = model_path
        self.nms_iou = nms_iou
        self._infer_semaphore = threading.BoundedSemaphore(max(1, max_concurrent))
        self.session = ort.InferenceSession(model_path, providers=["CPUExecutionProvider"])

        input_meta = self.session.get_inputs()[0]
        self.input_name = input_meta.name
        self.img_size = self._resolve_input_size(input_meta.shape, img_size)

        meta = self.session.get_modelmeta().custom_metadata_map or {}
        logger.info(
            "Loaded ONNX model '%s' (input=%s, shape=%s, img_size=%d, names=%s, date=%s)",
            os.path.basename(model_path),
            self.input_name,
            input_meta.shape,
            self.img_size,
            meta.get("names", "unknown"),
            meta.get("date", "unknown"),
        )

    @staticmethod
    def _resolve_input_size(shape: list, fallback: int) -> int:
        """Infer square input size from NCHW ONNX input shape when fixed."""
        if (
            len(shape) == 4
            and isinstance(shape[2], int)
            and isinstance(shape[3], int)
            and shape[2] > 0
            and shape[2] == shape[3]
        ):
            return shape[2]
        return fallback

    def _preprocess(self, img: np.ndarray) -> tuple[np.ndarray, float, int, int]:
        canvas, ratio, left, top = letterbox_image(img, self.img_size)
        blob = np.ascontiguousarray(
            canvas[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255.0
        )
        return blob, ratio, left, top

    def _postprocess(
        self,
        raw_output: np.ndarray,
        img_shape: tuple[int, int],
        ratio: float,
        left: int,
        top: int,
        conf: float,
    ) -> list[dict]:
        out = raw_output.T  # (anchors, 5) for 1-class YOLO detect export
        if out.ndim != 2 or out.shape[1] != 5:
            raise ModelOutputError("Unexpected model output shape.")

        scores = out[:, 4]
        keep = scores >= conf
        out, scores = out[keep], scores[keep]
        if len(out) == 0:
            return []

        h, w = img_shape
        cx, cy, bw, bh = out[:, 0], out[:, 1], out[:, 2], out[:, 3]
        x1 = np.clip((cx - bw / 2 - left) / ratio, 0, w)
        y1 = np.clip((cy - bh / 2 - top) / ratio, 0, h)
        x2 = np.clip((cx + bw / 2 - left) / ratio, 0, w)
        y2 = np.clip((cy + bh / 2 - top) / ratio, 0, h)

        xywh = np.stack([x1, y1, x2 - x1, y2 - y1], axis=1)
        idx = np.array(
            cv2.dnn.NMSBoxes(xywh.tolist(), scores.tolist(), float(conf), self.nms_iou)
        ).flatten()
        return [
            {
                "box": [float(x1[i]), float(y1[i]), float(x2[i]), float(y2[i])],
                "conf": round(float(scores[i]), 3),
            }
            for i in idx
        ]

    def detect(self, img: np.ndarray, conf: float) -> list[dict]:
        """Run pothole detection on a BGR image and return filtered bounding boxes."""
        blob, ratio, left, top = self._preprocess(img)
        with self._infer_semaphore:
            raw_output = self.session.run(None, {self.input_name: blob})[0][0]
        return self._postprocess(raw_output, img.shape[:2], ratio, left, top, conf)
