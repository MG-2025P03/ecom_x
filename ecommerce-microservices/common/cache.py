"""In-process TTL cache with statistics (the Caffeine equivalent). Use Redis when replicas must share a cache."""
import threading

from cachetools import TTLCache


class StatsCache:
    def __init__(self, maxsize: int = 500, ttl: int = 600):
        self._cache = TTLCache(maxsize=maxsize, ttl=ttl)
        self._lock = threading.RLock()
        self.maxsize, self.ttl = maxsize, ttl
        self.hits = self.misses = self.invalidations = 0

    def get(self, key):
        with self._lock:
            try:
                value = self._cache[key]
                self.hits += 1
                return value
            except KeyError:
                self.misses += 1
                return None

    def set(self, key, value) -> None:
        with self._lock:
            self._cache[key] = value

    def clear(self) -> None:
        with self._lock:
            self._cache.clear()
            self.invalidations += 1

    def stats(self) -> dict:
        with self._lock:
            total = self.hits + self.misses
            return {
                "size": len(self._cache), "max_size": self.maxsize, "ttl_seconds": self.ttl,
                "hits": self.hits, "misses": self.misses, "invalidations": self.invalidations,
                "hit_rate": round(self.hits / total, 3) if total else 0.0,
            }
