"""Unit tests for cache, rate limiter, and geocoding/municipality services."""
from io import BytesIO
import json
import os
import tempfile
import time
import unittest
from unittest.mock import patch
import urllib.error

from backend.exceptions import RateLimitExceededError
from backend.services.cache import TTLCache
from backend.services.geocoding import (
    GeocodeCache,
    haversine_meters,
    resolve_municipality,
    reverse_geocode,
)
from backend.services.rate_limiter import RateLimiter


class _FakeHTTPResponse:
    def __init__(self, payload: dict):
        self._buf = BytesIO(json.dumps(payload).encode("utf-8"))

    def read(self, *args):
        return self._buf.read(*args)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TTLCacheTests(unittest.TestCase):
    def test_put_and_get(self):
        cache = TTLCache(ttl_seconds=60, max_entries=10)
        key = cache.put({"count": 2})
        entry = cache.get(key)
        self.assertIsNotNone(entry)
        self.assertEqual(entry["count"], 2)

    def test_expired_entry_returns_none(self):
        cache = TTLCache(ttl_seconds=0, max_entries=10)
        key = cache.put({"count": 1})
        time.sleep(0.01)
        self.assertIsNone(cache.get(key))

    def test_evicts_oldest_when_full(self):
        cache = TTLCache(ttl_seconds=60, max_entries=2)
        k1 = cache.put({"id": 1})
        time.sleep(0.005)
        k2 = cache.put({"id": 2})
        time.sleep(0.005)
        k3 = cache.put({"id": 3})
        self.assertIsNone(cache.get(k1))
        self.assertIsNotNone(cache.get(k2))
        self.assertIsNotNone(cache.get(k3))


class RateLimiterTests(unittest.TestCase):
    def test_enforces_limit_per_ip_and_bucket(self):
        limiter = RateLimiter(window_seconds=60)
        limiter.check("1.2.3.4", "predict", 2)
        limiter.check("1.2.3.4", "predict", 2)
        with self.assertRaises(RateLimitExceededError):
            limiter.check("1.2.3.4", "predict", 2)
        limiter.check("1.2.3.4", "ticket", 2)
        limiter.check("5.6.7.8", "predict", 2)

    def test_prunes_stale_keys_and_bounds_map_size(self):
        limiter = RateLimiter(window_seconds=0, max_keys=2)
        limiter.check("10.0.0.1", "predict", 5)
        time.sleep(0.01)
        limiter.check("10.0.0.2", "predict", 5)
        time.sleep(0.01)
        limiter.check("10.0.0.3", "predict", 5)
        self.assertLessEqual(len(limiter._hits), 2)
        self.assertNotIn(("10.0.0.1", "predict"), limiter._hits)

        # Active window max_keys cap
        active = RateLimiter(window_seconds=60, max_keys=2)
        active.check("1.1.1.1", "predict", 5)
        time.sleep(0.005)
        active.check("2.2.2.2", "predict", 5)
        time.sleep(0.005)
        active.check("3.3.3.3", "predict", 5)
        self.assertEqual(len(active._hits), 2)
        self.assertNotIn(("1.1.1.1", "predict"), active._hits)


class GeocodingTests(unittest.TestCase):
    def test_haversine_meters(self):
        self.assertAlmostEqual(haversine_meters(22.7196, 75.8577, 22.7196, 75.8577), 0.0)
        dist = haversine_meters(22.7196, 75.8577, 22.7206, 75.8577)
        self.assertGreater(dist, 100)
        self.assertLess(dist, 120)

    def test_reverse_geocode_parses_and_caches_rounded_coords(self):
        cache = GeocodeCache(ttl_seconds=60, max_entries=10, precision=4)
        payload = {
            "display_name": "MG Road, Indore, MP",
            "address": {"city": "Indore", "state": "Madhya Pradesh"},
        }
        with patch("urllib.request.urlopen", return_value=_FakeHTTPResponse(payload)) as mock_open:
            first = reverse_geocode(22.71961, 75.85771, cache=cache, retries=0)
            second = reverse_geocode(22.71964, 75.85774, cache=cache, retries=0)
        self.assertEqual(first, {"place": "Indore", "address": "MG Road, Indore, MP"})
        self.assertEqual(second, first)
        self.assertEqual(mock_open.call_count, 1)

    def test_reverse_geocode_retries_transient_error_and_handles_failure(self):
        cache = GeocodeCache(ttl_seconds=60)
        payload = {"display_name": "Bhopal Road", "address": {"town": "Bhopal"}}
        err_503 = urllib.error.HTTPError("http://example.com", 503, "Busy", {}, None)
        with patch(
            "urllib.request.urlopen",
            side_effect=[err_503, _FakeHTTPResponse(payload)],
        ) as mock_open:
            res = reverse_geocode(23.2599, 77.4126, cache=cache, retries=1, backoff_seconds=0)
        self.assertEqual(res, {"place": "Bhopal", "address": "Bhopal Road"})
        self.assertEqual(mock_open.call_count, 2)

        with patch("urllib.request.urlopen", side_effect=OSError("network down")):
            failed = reverse_geocode(10.0, 20.0, cache=cache, retries=0)
        self.assertIsNone(failed)

    def test_resolve_municipality(self):
        with tempfile.TemporaryDirectory() as tmp:
            muni_path = os.path.join(tmp, "municipalities.json")
            with open(muni_path, "w", encoding="utf-8") as f:
                json.dump(
                    {"indore": {"name": "Indore Municipal Corporation", "email": "road@indore.example"}},
                    f,
                )
            self.assertEqual(
                resolve_municipality("Indore", muni_path),
                ("Indore Municipal Corporation", "road@indore.example"),
            )
            self.assertEqual(
                resolve_municipality("Ujjain", muni_path),
                ("Ujjain Municipal Authority", None),
            )
            self.assertEqual(
                resolve_municipality(None, muni_path),
                ("Unassigned (location lookup failed)", None),
            )


if __name__ == "__main__":
    unittest.main()
