"""Application configuration and filesystem path settings."""
from dataclasses import dataclass
import logging
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@dataclass(frozen=True)
class Settings:
    """Configuration values for the Pothole Detector backend."""

    base_dir: str = BASE_DIR
    model_path: str = os.path.join(BASE_DIR, "best.onnx")
    municipalities_path: str = os.path.join(BASE_DIR, "municipalities.json")
    db_path: str = os.path.join(BASE_DIR, "tickets.db")
    evidence_dir: str = os.path.join(BASE_DIR, "evidence")
    outbox_dir: str = os.path.join(BASE_DIR, "outbox")
    log_level: str = "INFO"
    cors_origins: tuple[str, ...] = ("*",)

    img_size: int = 640
    max_upload_bytes: int = 10 * 1024 * 1024
    max_image_pixels: int = 50_000_000
    max_concurrent_inferences: int = 2
    nms_iou: float = 0.45
    conf_min: float = 0.05
    conf_max: float = 0.95
    preview_max_dim: int = 1280
    jpeg_quality: int = 85

    dedupe_meters: float = 30.0
    dedupe_hours: int = 24
    cache_ttl_seconds: int = 900
    cache_max_entries: int = 100

    predict_rate_limit: int = 20
    ticket_rate_limit: int = 10
    rate_window_seconds: int = 60
    rate_max_keys: int = 10_000

    nominatim_url: str = "https://nominatim.openstreetmap.org/reverse"
    nominatim_user_agent: str = "pothole-detector-learning-project/1.0"
    nominatim_timeout_seconds: int = 8

    @classmethod
    def from_env(cls) -> "Settings":
        """Build settings with optional environment variable overrides."""
        defaults = cls()
        raw_origins = os.getenv("POTHOLE_CORS_ORIGINS", "")
        cors_origins = (
            tuple(o.strip() for o in raw_origins.split(",") if o.strip())
            if raw_origins.strip()
            else defaults.cors_origins
        )
        return cls(
            model_path=os.getenv("POTHOLE_MODEL_PATH", defaults.model_path),
            municipalities_path=os.getenv(
                "POTHOLE_MUNICIPALITIES_PATH", defaults.municipalities_path
            ),
            db_path=os.getenv("POTHOLE_DB_PATH", defaults.db_path),
            evidence_dir=os.getenv("POTHOLE_EVIDENCE_DIR", defaults.evidence_dir),
            outbox_dir=os.getenv("POTHOLE_OUTBOX_DIR", defaults.outbox_dir),
            log_level=os.getenv("POTHOLE_LOG_LEVEL", defaults.log_level).upper(),
            cors_origins=cors_origins,
            max_concurrent_inferences=max(
                1,
                int(
                    os.getenv(
                        "POTHOLE_MAX_CONCURRENT_INFERENCES",
                        str(defaults.max_concurrent_inferences),
                    )
                ),
            ),
        )


def ensure_storage_dirs(settings: Settings) -> None:
    """Create directories needed for evidence photos and outbox letters."""
    os.makedirs(settings.evidence_dir, exist_ok=True)
    os.makedirs(settings.outbox_dir, exist_ok=True)


def configure_logging(level_name: str = "INFO") -> None:
    """Configure backend logging without clobbering existing root handlers."""
    level = getattr(logging, level_name.upper(), logging.INFO)
    backend_logger = logging.getLogger("backend")
    backend_logger.setLevel(level)
    if not logging.getLogger().handlers and not backend_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
        )
        backend_logger.addHandler(handler)
        backend_logger.propagate = False
