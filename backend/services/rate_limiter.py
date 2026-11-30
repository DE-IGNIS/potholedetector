"""In-memory sliding-window rate limiter."""
from collections import defaultdict, deque
import logging
import threading
import time

from fastapi import Request

from backend.exceptions import RateLimitExceededError

logger = logging.getLogger(__name__)


def get_client_ip(request: Request) -> str:
    """Extract client IP, preferring Cloudflare's connecting IP header."""
    cf_ip = request.headers.get("cf-connecting-ip")
    if cf_ip:
        return cf_ip
    return request.client.host if request.client else "unknown"


class RateLimiter:
    """Per-IP, per-bucket sliding window rate limiter."""

    def __init__(self, window_seconds: int = 60):
        self._window_seconds = window_seconds
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, client_ip: str, bucket: str, per_window: int) -> None:
        """Record a hit or raise RateLimitExceededError if quota is exceeded."""
        now = time.time()
        key = (client_ip, bucket)
        with self._lock:
            queue = self._hits[key]
            while queue and now - queue[0] > self._window_seconds:
                queue.popleft()
            if len(queue) >= per_window:
                logger.warning(
                    "Rate limit exceeded for ip=%s bucket=%s (%d/%ds)",
                    client_ip,
                    bucket,
                    per_window,
                    self._window_seconds,
                )
                raise RateLimitExceededError(
                    "Too many requests. Wait a minute and try again."
                )
            queue.append(now)

    def limit_request(self, request: Request, bucket: str, per_window: int) -> None:
        """Apply rate limiting to an incoming FastAPI request."""
        self.check(get_client_ip(request), bucket, per_window)
