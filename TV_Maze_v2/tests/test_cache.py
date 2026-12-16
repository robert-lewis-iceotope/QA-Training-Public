"""Unit tests for cache.TTLCache."""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cache import MISSING, TTLCache  # noqa: E402


class TTLCacheTests(unittest.TestCase):
    def test_miss_then_hit(self):
        cache = TTLCache(60)
        self.assertIs(cache.get("k"), MISSING)
        cache.set("k", 1)
        self.assertEqual(cache.get("k"), 1)

    def test_none_is_a_cacheable_value(self):
        cache = TTLCache(60)
        cache.set("k", None)
        self.assertIsNone(cache.get("k"))

    def test_entries_expire(self):
        cache = TTLCache(10)
        with mock.patch("cache.time.monotonic", return_value=100.0):
            cache.set("k", 1)
        with mock.patch("cache.time.monotonic", return_value=109.9):
            self.assertEqual(cache.get("k"), 1)
        with mock.patch("cache.time.monotonic", return_value=110.0):
            self.assertIs(cache.get("k"), MISSING)

    def test_full_cache_drops_expired_then_oldest(self):
        cache = TTLCache(10, max_entries=2)
        with mock.patch("cache.time.monotonic", return_value=0.0):
            cache.set("old", 1)
        with mock.patch("cache.time.monotonic", return_value=5.0):
            cache.set("a", 2)
        with mock.patch("cache.time.monotonic", return_value=12.0):
            cache.set("b", 3)  # "old" has expired, so it goes first
            self.assertEqual((cache.get("a"), cache.get("b")), (2, 3))
            cache.set("c", 4)  # nothing expired: the oldest ("a") goes
            self.assertIs(cache.get("a"), MISSING)
        self.assertEqual(len(cache), 2)

    def test_clear(self):
        cache = TTLCache(60)
        cache.set("k", 1)
        cache.clear()
        self.assertEqual(len(cache), 0)


if __name__ == "__main__":
    unittest.main()
