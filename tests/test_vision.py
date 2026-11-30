"""Unit tests for image utilities and ONNX detector post-processing."""
from io import BytesIO
import os
import unittest

import cv2
import numpy as np
from PIL import Image

from backend.config import Settings
from backend.exceptions import InvalidImageError, ModelOutputError
from backend.vision.detector import PotholeDetector
from backend.vision.image import (
    annotate_detections,
    decode_image,
    encode_jpeg,
    extract_exif_location,
    letterbox_image,
    resize_to_max_dim,
)


class ImageUtilsTests(unittest.TestCase):
    def _make_png_bytes(self, width=320, height=240) -> bytes:
        arr = np.zeros((height, width, 3), dtype=np.uint8)
        ok, buf = cv2.imencode(".png", arr)
        self.assertTrue(ok)
        return buf.tobytes()

    def test_decode_valid_and_invalid(self):
        png_bytes = self._make_png_bytes(100, 80)
        img = decode_image(png_bytes)
        self.assertEqual(img.shape, (80, 100, 3))
        with self.assertRaises(InvalidImageError):
            decode_image(b"not an image")
        with self.assertRaises(InvalidImageError):
            decode_image(png_bytes, max_pixels=5_000)

    def test_letterbox_and_resize(self):
        img = np.zeros((300, 600, 3), dtype=np.uint8)
        canvas, ratio, left, top = letterbox_image(img, 640)
        self.assertEqual(canvas.shape, (640, 640, 3))
        self.assertAlmostEqual(ratio, 640 / 600)
        self.assertEqual(left, 0)
        self.assertEqual(top, 160)

        large = np.zeros((2000, 1000, 3), dtype=np.uint8)
        resized = resize_to_max_dim(large, 1280)
        self.assertEqual(max(resized.shape[:2]), 1280)

        small = np.zeros((400, 300, 3), dtype=np.uint8)
        self.assertIs(resize_to_max_dim(small, 1280), small)

    def test_annotate_and_encode_jpeg(self):
        img = np.zeros((200, 200, 3), dtype=np.uint8)
        vis = annotate_detections(img, [{"box": [10.0, 20.0, 80.0, 90.0], "conf": 0.88}])
        self.assertEqual(vis.shape, img.shape)
        jpg = encode_jpeg(vis, 85)
        self.assertTrue(jpg.startswith(b"\xff\xd8"))

    def test_extract_exif_location(self):
        self.assertIsNone(extract_exif_location(self._make_png_bytes()))
        # Build a JPEG with EXIF GPS IFD
        pil_img = Image.new("RGB", (32, 32))
        exif = pil_img.getexif()
        exif[0x8825] = {
            1: "N",
            2: (22.0, 43.0, 10.56),
            3: "E",
            4: (75.0, 51.0, 27.72),
        }
        buf = BytesIO()
        pil_img.save(buf, format="JPEG", exif=exif)
        loc = extract_exif_location(buf.getvalue())
        self.assertIsNotNone(loc)
        self.assertAlmostEqual(loc["lat"], 22.7196, places=4)
        self.assertAlmostEqual(loc["lon"], 75.8577, places=4)


class DetectorTests(unittest.TestCase):
    def test_real_model_runs_on_blank_image(self):
        cfg = Settings()
        if not os.path.exists(cfg.model_path):
            self.skipTest("best.onnx not present")
        detector = PotholeDetector(cfg.model_path, cfg.img_size, cfg.nms_iou)
        img = np.zeros((480, 640, 3), dtype=np.uint8)
        dets = detector.detect(img, 0.25)
        self.assertIsInstance(dets, list)

    def test_postprocess_invalid_shape_raises(self):
        cfg = Settings()
        if not os.path.exists(cfg.model_path):
            self.skipTest("best.onnx not present")
        detector = PotholeDetector(cfg.model_path, cfg.img_size, cfg.nms_iou)
        with self.assertRaises(ModelOutputError):
            detector._postprocess(np.zeros((6, 10), dtype=np.float32), (480, 640), 1.0, 0, 0, 0.25)

    def test_resolves_square_input_size_and_validates_missing_model(self):
        self.assertEqual(PotholeDetector._resolve_input_size([1, 3, 960, 960], 640), 960)
        self.assertEqual(PotholeDetector._resolve_input_size([1, 3, "h", "w"], 640), 640)
        with self.assertRaises(FileNotFoundError):
            PotholeDetector("/nonexistent/model.onnx")


if __name__ == "__main__":
    unittest.main()
