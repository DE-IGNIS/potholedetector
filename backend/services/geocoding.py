"""Geographic distance, cached Nominatim reverse geocoding, and municipality lookup."""
import json
import logging
import math
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

logger = logging.getLogger(__name__)

EARTH_RADIUS_METERS = 6_371_000
PLACE_PRIORITY_KEYS = ("city", "town", "village", "municipality", "suburb", "county")
TRANSIENT_HTTP_CODES = {429, 500, 502, 503, 504}


class GeocodeCache:
    """Thread-safe TTL cache keyed by rounded (lat, lon) coordinates."""

    def __init__(self, ttl_seconds: int = 3600, max_entries: int = 512, precision: int = 4):
        self._ttl = ttl_seconds
        self._max_entries = max(1, max_entries)
        self._precision = precision
        self._entries: dict[tuple[float, float], tuple[float, dict]] = {}
        self._lock = threading.Lock()

    def _key(self, lat: float, lon: float) -> tuple[float, float]:
        return (round(lat, self._precision), round(lon, self._precision))

    def get(self, lat: float, lon: float) -> dict | None:
        key = self._key(lat, lon)
        now = time.time()
        with self._lock:
            item = self._entries.get(key)
            if not item:
                return None
            ts, value = item
            if now - ts > self._ttl:
                del self._entries[key]
                return None
            return dict(value)

    def put(self, lat: float, lon: float, value: dict) -> None:
        key = self._key(lat, lon)
        now = time.time()
        with self._lock:
            expired = [k for k, (ts, _) in self._entries.items() if now - ts > self._ttl]
            for k in expired:
                del self._entries[k]
            if key not in self._entries and len(self._entries) >= self._max_entries:
                oldest = min(self._entries, key=lambda k: self._entries[k][0])
                del self._entries[oldest]
            self._entries[key] = (now, dict(value))

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()


_default_geocode_cache = GeocodeCache()


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two (lat, lon) points in meters."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (
        math.sin((p2 - p1) / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_METERS * math.asin(math.sqrt(a))


def reverse_geocode(
    lat: float,
    lon: float,
    nominatim_url: str = "https://nominatim.openstreetmap.org/reverse",
    user_agent: str = "pothole-detector-learning-project/1.0",
    timeout: int = 8,
    cache: GeocodeCache | None = _default_geocode_cache,
    retries: int = 1,
    backoff_seconds: float = 1.0,
) -> dict | None:
    """Resolve coordinates into a place name and display address via Nominatim."""
    if cache is not None:
        cached = cache.get(lat, lon)
        if cached is not None:
            return cached

    query = urllib.parse.urlencode(
        {"format": "jsonv2", "lat": lat, "lon": lon, "zoom": 14, "addressdetails": 1}
    )
    req = urllib.request.Request(f"{nominatim_url}?{query}", headers={"User-Agent": user_agent})

    payload = None
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                payload = json.load(response)
            break
        except urllib.error.HTTPError as exc:
            if exc.code in TRANSIENT_HTTP_CODES and attempt < retries:
                time.sleep(backoff_seconds * (attempt + 1))
                continue
            logger.warning("Reverse geocoding HTTP %d for (%.5f, %.5f)", exc.code, lat, lon)
            return None
        except Exception as exc:
            if attempt < retries:
                time.sleep(backoff_seconds * (attempt + 1))
                continue
            logger.warning("Reverse geocoding failed for (%.5f, %.5f): %s", lat, lon, exc)
            return None

    address = payload.get("address", {})
    place = next((address[k] for k in PLACE_PRIORITY_KEYS if address.get(k)), None)
    result = {"place": place, "address": payload.get("display_name")}
    if cache is not None:
        cache.put(lat, lon, result)
    return result


def load_municipalities(path: str) -> dict[str, dict]:
    """Load municipality routing entries keyed by lowercase place name."""
    try:
        with open(path, encoding="utf-8") as f:
            return {k.lower(): v for k, v in json.load(f).items()}
    except FileNotFoundError:
        return {}
    except Exception as exc:
        logger.warning("Failed to load municipalities from '%s': %s", path, exc)
        return {}


def resolve_municipality(place: str | None, municipalities_path: str) -> tuple[str, str | None]:
    """Map a place name to its municipal authority name and optional email."""
    if not place:
        return "Unassigned (location lookup failed)", None
    table = load_municipalities(municipalities_path)
    entry = table.get(place.lower())
    if entry:
        return entry["name"], entry.get("email")
    return f"{place} Municipal Authority", None
