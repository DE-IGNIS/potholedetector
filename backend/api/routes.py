"""FastAPI route definitions for health, prediction, and ticket creation."""
import base64
from datetime import datetime, timezone
import logging
import secrets

from fastapi import APIRouter, File, Form, Request, UploadFile

from backend.api.schemas import TicketIn
from backend.config import Settings
from backend.exceptions import (
    DetectionExpiredError,
    NoPotholesError,
    PayloadTooLargeError,
)
from backend.services.cache import TTLCache
from backend.services.geocoding import resolve_municipality
from backend.services.rate_limiter import RateLimiter
from backend.storage.database import TicketRepository
from backend.storage.files import save_evidence_image, write_outbox_letter
from backend.vision.detector import PotholeDetector
from backend.vision.image import (
    annotate_detections,
    decode_image,
    encode_jpeg,
    extract_exif_location,
    resize_to_max_dim,
)

logger = logging.getLogger(__name__)


def create_router(
    settings: Settings,
    rate_limiter: RateLimiter,
    detector: PotholeDetector,
    cache: TTLCache,
    repo: TicketRepository,
    geocoder,
) -> APIRouter:
    """Create the API router wired directly to vision, cache, and storage."""
    router = APIRouter()

    @router.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @router.post("/predict")
    def predict(
        request: Request,
        file: UploadFile = File(...),
        conf: float = Form(0.25),
    ) -> dict:
        rate_limiter.limit_request(request, "predict", settings.predict_rate_limit)
        data = file.file.read(settings.max_upload_bytes + 1)
        if len(data) > settings.max_upload_bytes:
            raise PayloadTooLargeError("Image is larger than 10 MB.")

        img = decode_image(data, max_pixels=settings.max_image_pixels)
        clamped_conf = min(max(conf, settings.conf_min), settings.conf_max)

        detections = detector.detect(img, clamped_conf)
        annotated = annotate_detections(img, detections)
        preview = resize_to_max_dim(annotated, settings.preview_max_dim)
        jpg = encode_jpeg(preview, settings.jpeg_quality)

        detection_id = cache.put(
            {
                "count": len(detections),
                "jpg": jpg,
                "max_conf": max((d["conf"] for d in detections), default=0.0),
            }
        )
        exif_loc = extract_exif_location(data)
        logger.info(
            "Prediction %s: %d pothole(s) detected (conf=%.2f, exif=%s)",
            detection_id,
            len(detections),
            clamped_conf,
            bool(exif_loc),
        )
        return {
            "detection_id": detection_id,
            "count": len(detections),
            "detections": detections,
            "exif_location": exif_loc,
            "image": "data:image/jpeg;base64," + base64.b64encode(jpg).decode(),
        }

    @router.post("/ticket")
    def create_ticket(request: Request, body: TicketIn) -> dict:
        rate_limiter.limit_request(request, "ticket", settings.ticket_rate_limit)
        det = cache.get(body.detection_id)
        if not det:
            raise DetectionExpiredError(
                "This detection expired. Please upload the photo again."
            )
        if det["count"] < 1:
            raise NoPotholesError("No potholes were detected in this photo.")

        existing = repo.find_recent_nearby(
            body.lat,
            body.lon,
            dedupe_hours=settings.dedupe_hours,
            dedupe_meters=settings.dedupe_meters,
        )
        if existing:
            ticket = repo.row_to_ticket(existing, duplicate=True)
            logger.info(
                "Duplicate ticket %s matched within %dm",
                ticket["ticket_id"],
                int(settings.dedupe_meters),
            )
            return ticket

        geo = (
            geocoder(
                body.lat,
                body.lon,
                nominatim_url=settings.nominatim_url,
                user_agent=settings.nominatim_user_agent,
                timeout=settings.nominatim_timeout_seconds,
            )
            or {}
        )
        municipality, email = resolve_municipality(
            geo.get("place"), settings.municipalities_path
        )

        now = datetime.now(timezone.utc)
        ticket_id = f"PH-{now:%Y%m%d}-{secrets.token_hex(3).upper()}"
        created_at = now.isoformat(timespec="seconds")
        row = (
            ticket_id,
            created_at,
            body.lat,
            body.lon,
            geo.get("place"),
            geo.get("address"),
            municipality,
            email,
            det["count"],
            det["max_conf"],
            "Filed",
        )

        save_evidence_image(settings.evidence_dir, ticket_id, det["jpg"])
        repo.insert(row)
        ticket = repo.row_to_ticket(row)
        write_outbox_letter(settings.outbox_dir, ticket, email, det["max_conf"])
        logger.info(
            "Filed ticket %s -> %s (%d pothole(s))",
            ticket_id,
            municipality,
            det["count"],
        )
        return ticket

    return router
