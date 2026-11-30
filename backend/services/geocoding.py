"""Geographic distance, Nominatim reverse geocoding, and municipality lookup."""
import json
import logging
import math
import urllib.parse
import urllib.request

logger = logging.getLogger(__name__)

EARTH_RADIUS_METERS = 6_371_000
PLACE_PRIORITY_KEYS = ("city", "town", "village", "municipality", "suburb", "county")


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
) -> dict | None:
    """Resolve coordinates into a place name and display address via Nominatim."""
    query = urllib.parse.urlencode(
        {"format": "jsonv2", "lat": lat, "lon": lon, "zoom": 14, "addressdetails": 1}
    )
    req = urllib.request.Request(f"{nominatim_url}?{query}", headers={"User-Agent": user_agent})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            payload = json.load(response)
    except Exception as exc:
        logger.warning("Reverse geocoding failed for (%.5f, %.5f): %s", lat, lon, exc)
        return None
    address = payload.get("address", {})
    place = next((address[k] for k in PLACE_PRIORITY_KEYS if address.get(k)), None)
    return {"place": place, "address": payload.get("display_name")}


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
