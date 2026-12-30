"""Thread-safe in-memory cache fallback for single-process `local` profile (Part C2 & E4)."""

from __future__ import annotations

import threading
import time
from collections import deque


class InMemoryCache:
    """In-memory implementation of CacheBackend with TTL expiry and `novaos:{env}:` prefixing."""

    def __init__(self, prefix: str = "novaos:development:") -> None:
        self._prefix = prefix
        self._lock = threading.RLock()
        self._values: dict[str, tuple[str, float]] = {}
        self._locks: dict[str, tuple[str, float]] = {}
        self._rate_hits: dict[str, deque[float]] = {}

    @property
    def backend_name(self) -> str:
        return "memory"

    @property
    def degraded(self) -> bool:
        return False

    def _k(self, key: str) -> str:
        return key if key.startswith(self._prefix) else f"{self._prefix}{key}"

    def _prune_key(self, full_key: str, now: float) -> None:
        entry = self._values.get(full_key)
        if entry is not None and entry[1] <= now:
            self._values.pop(full_key, None)

    def ping(self) -> bool:
        return True

    def get(self, key: str) -> str | None:
        now = time.monotonic()
        full_key = self._k(key)
        with self._lock:
            self._prune_key(full_key, now)
            entry = self._values.get(full_key)
            return entry[0] if entry is not None else None

    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        if ttl_seconds <= 0:
            raise ValueError("Every cache key must have a positive TTL (Part E4).")
        full_key = self._k(key)
        with self._lock:
            self._values[full_key] = (value, time.monotonic() + ttl_seconds)

    def delete(self, key: str) -> None:
        with self._lock:
            self._values.pop(self._k(key), None)

    def exists(self, key: str) -> bool:
        return self.get(key) is not None

    def flush(self) -> None:
        with self._lock:
            self._values.clear()
            self._locks.clear()
            self._rate_hits.clear()

    def acquire_lock(self, name: str, owner: str, ttl_seconds: int) -> bool:
        if ttl_seconds <= 0:
            raise ValueError("Lock TTL must be positive.")
        now = time.monotonic()
        full_key = self._k(f"lock:{name}")
        with self._lock:
            existing = self._locks.get(full_key)
            if existing is None or existing[1] <= now or existing[0] == owner:
                self._locks[full_key] = (owner, now + ttl_seconds)
                return True
            return False

    def release_lock(self, name: str, owner: str) -> bool:
        full_key = self._k(f"lock:{name}")
        with self._lock:
            existing = self._locks.get(full_key)
            if existing is not None and existing[0] == owner:
                self._locks.pop(full_key, None)
                return True
            return False

    def allow_rate_limit(self, bucket: str, limit: int, window_seconds: int) -> bool:
        now = time.monotonic()
        cutoff = now - window_seconds
        full_key = self._k(f"rl:{bucket}")
        with self._lock:
            hits = self._rate_hits.setdefault(full_key, deque())
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= limit:
                return False
            hits.append(now)
            return True

    def set_cooldown(self, provider_id: str, seconds: int) -> None:
        self.set(f"cooldown:{provider_id}", "1", ttl_seconds=max(1, seconds))

    def is_cooling_down(self, provider_id: str) -> bool:
        return self.exists(f"cooldown:{provider_id}")
