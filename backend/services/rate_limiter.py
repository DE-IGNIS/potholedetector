"""In-memory sliding-window rate limiter with bounded key storage."""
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
    """Per-IP, per-bucket sliding window rate limiter with stale-key eviction."""

    def __init__(self, window_seconds: int = 60, max_keys: int = 10_000):
        self._window_seconds = window_seconds
        self._max_keys = max(1, max_keys)
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._last_sweep = time.time()
        self._lock = threading.Lock()

    def _prune_stale_keys(self, now: float) -> None:
        cutoff = now - self._window_seconds
        stale = [k for k, q in self._hits.items() if not q or q[-1] <= cutoff]
        for key in stale:
            del self._hits[key]
        self._last_sweep = now

    def check(self, client_ip: str, bucket: str, per_window: int) -> None:
        """Record a hit or raise RateLimitExceededError if quota is exceeded."""
        now = time.time()
        key = (client_ip, bucket)
        with self._lock:
            if (
                now - self._last_sweep >= self._window_seconds
                or len(self._hits) >= self._max_keys
            ):
                self._prune_stale_keys(now)

            if key not in self._hits and len(self._hits) >= self._max_keys:
                oldest_key = min(self._hits, key=lambda k: self._hits[k][-1])
                del self._hits[oldest_key]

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
