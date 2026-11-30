"""Thread-safe bounded in-memory TTL cache."""
import secrets
import threading
import time


class TTLCache:
    """Short-lived in-memory cache with per-entry TTL and max capacity eviction."""

    def __init__(self, ttl_seconds: int = 900, max_entries: int = 100):
        self._ttl = ttl_seconds
        self._max_entries = max_entries
        self._entries: dict[str, dict] = {}
        self._lock = threading.Lock()

    def _evict_expired(self, now: float) -> None:
        expired = [k for k, v in self._entries.items() if now - v["t"] > self._ttl]
        for key in expired:
            del self._entries[key]

    def put(self, entry: dict) -> str:
        """Store an entry and return a freshly generated URL-safe token."""
        now = time.time()
        with self._lock:
            self._evict_expired(now)
            while len(self._entries) >= self._max_entries:
                oldest_key = min(self._entries, key=lambda k: self._entries[k]["t"])
                del self._entries[oldest_key]
            key = secrets.token_urlsafe(12)
            self._entries[key] = {**entry, "t": now}
            return key

    def get(self, key: str) -> dict | None:
        """Retrieve a non-expired entry by key, or None."""
        now = time.time()
        with self._lock:
            value = self._entries.get(key)
            if not value or now - value["t"] > self._ttl:
                return None
            return value
