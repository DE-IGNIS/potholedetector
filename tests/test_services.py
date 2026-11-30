"""Unit tests for cache, rate limiter, and geocoding/municipality services."""
import json
import os
import tempfile
import time
import unittest

from backend.exceptions import RateLimitExceededError
from backend.services.cache import TTLCache
from backend.services.geocoding import haversine_meters, resolve_municipality
from backend.services.rate_limiter import RateLimiter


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
        # Separate bucket and separate IP remain unaffected
        limiter.check("1.2.3.4", "ticket", 2)
        limiter.check("5.6.7.8", "predict", 2)


class GeocodingTests(unittest.TestCase):
    def test_haversine_meters(self):
        self.assertAlmostEqual(haversine_meters(22.7196, 75.8577, 22.7196, 75.8577), 0.0)
        dist = haversine_meters(22.7196, 75.8577, 22.7206, 75.8577)
        self.assertGreater(dist, 100)
        self.assertLess(dist, 120)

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
