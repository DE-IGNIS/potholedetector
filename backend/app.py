"""FastAPI application factory and dependency wiring."""
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.api.routes import create_router
from backend.config import Settings, configure_logging, ensure_storage_dirs
from backend.exceptions import AppError
from backend.services.cache import TTLCache
from backend.services.geocoding import reverse_geocode
from backend.services.rate_limiter import RateLimiter
from backend.storage.database import TicketRepository
from backend.vision.detector import PotholeDetector

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    detector: PotholeDetector | None = None,
    geocoder=reverse_geocode,
) -> FastAPI:
    """Build and configure the FastAPI application instance."""
    cfg = settings or Settings.from_env()
    configure_logging(cfg.log_level)
    ensure_storage_dirs(cfg)

    cache = TTLCache(
        ttl_seconds=cfg.cache_ttl_seconds,
        max_entries=cfg.cache_max_entries,
    )
    rate_limiter = RateLimiter(
        window_seconds=cfg.rate_window_seconds,
        max_keys=cfg.rate_max_keys,
    )
    repo = TicketRepository(cfg.db_path)
    model = detector or PotholeDetector(
        model_path=cfg.model_path,
        img_size=cfg.img_size,
        nms_iou=cfg.nms_iou,
        max_concurrent=cfg.max_concurrent_inferences,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        repo.close()
        logger.info("Closed SQLite ticket repository")

    app = FastAPI(title="Pothole Detector", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(cfg.cors_origins),
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @app.exception_handler(AppError)
    def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        log_fn = logger.error if exc.status_code >= 500 else logger.warning
        log_fn("%s %s -> %d: %s", request.method, request.url.path, exc.status_code, exc.message)
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

    app.include_router(
        create_router(cfg, rate_limiter, model, cache, repo, geocoder)
    )
    app.state.repo = repo
    app.state.cache = cache
    app.state.settings = cfg

    logger.info(
        "Backend initialized (db=%s, evidence=%s, outbox=%s, cors=%s)",
        cfg.db_path,
        cfg.evidence_dir,
        cfg.outbox_dir,
        cfg.cors_origins,
    )
    return app
