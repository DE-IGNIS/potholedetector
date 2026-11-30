"""Image decoding, resizing, annotation, JPEG encoding, and EXIF GPS extraction."""
from io import BytesIO

import cv2
import numpy as np
from PIL import Image

from backend.exceptions import InvalidImageError


def decode_image(data: bytes) -> np.ndarray:
    """Decode raw image bytes into a BGR OpenCV array."""
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise InvalidImageError("Could not read that image.")
    return img


def letterbox_image(
    img: np.ndarray,
    target_size: int = 640,
) -> tuple[np.ndarray, float, int, int]:
    """Resize image preserving aspect ratio onto a padded square canvas."""
    h, w = img.shape[:2]
    ratio = min(target_size / h, target_size / w)
    new_w, new_h = round(w * ratio), round(h * ratio)
    resized = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
    top, left = (target_size - new_h) // 2, (target_size - new_w) // 2
    canvas = np.full((target_size, target_size, 3), 114, dtype=np.uint8)
    canvas[top:top + new_h, left:left + new_w] = resized
    return canvas, ratio, left, top


def resize_to_max_dim(img: np.ndarray, max_dim: int = 1280) -> np.ndarray:
    """Downscale image so its longest side does not exceed max_dim."""
    h, w = img.shape[:2]
    scale = max_dim / max(h, w)
    if scale >= 1:
        return img
    return cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)


def encode_jpeg(img: np.ndarray, quality: int = 85) -> bytes:
    """Encode an OpenCV image array as JPEG bytes."""
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise InvalidImageError("Could not encode annotated image.")
    return buf.tobytes()


def annotate_detections(img: np.ndarray, detections: list[dict]) -> np.ndarray:
    """Draw bounding boxes and confidence labels onto a copy of the image."""
    vis = img.copy()
    thickness = max(2, round(max(img.shape[:2]) / 400))
    color = (41, 198, 255)  # BGR yellow
    for det in detections:
        x1, y1, x2, y2 = (int(v) for v in det["box"])
        cv2.rectangle(vis, (x1, y1), (x2, y2), color, thickness)
        cv2.putText(
            vis,
            f'{det["conf"]:.2f}',
            (x1, max(y1 - 6, 14)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.3 * thickness + 0.3,
            color,
            max(1, thickness - 1),
        )
    return vis


def _dms_to_decimal(value, ref: str) -> float:
    degrees, minutes, seconds = (float(x) for x in value)
    decimal = degrees + minutes / 60 + seconds / 3600
    return -decimal if ref in ("S", "W") else decimal


def extract_exif_location(data: bytes) -> dict[str, float] | None:
    """Return GPS position stored in photo EXIF metadata, or None."""
    try:
        gps = Image.open(BytesIO(data)).getexif().get_ifd(0x8825)
        if not gps:
            return None
        lat = _dms_to_decimal(gps[2], gps[1])
        lon = _dms_to_decimal(gps[4], gps[3])
        if abs(lat) > 90 or abs(lon) > 180 or (lat == 0 and lon == 0):
            return None
        return {"lat": round(lat, 6), "lon": round(lon, 6)}
    except Exception:
        return None
