"""Redis cache and coordination backend (Part E4).

Every key is prefixed with `novaos:{env}:` and carries an explicit expiry TTL.
If Redis fails at runtime, operations degrade safely and `degraded` flips True so
external actions requiring a lock can pause rather than risk duplicates.
"""

from __future__ import annotations

import logging
import time
from typing import Any

import redis

logger = logging.getLogger(__name__)

_RELEASE_LOCK_LUA = """
if redis.call("get", KEYS[1]) == ARGV[1] then
    return redis.call("del", KEYS[1])
else
    return 0
end
"""


class RedisCache:
    """Redis implementation of CacheBackend with safe degraded-mode error handling."""

    def __init__(self, redis_url: str, prefix: str = "novaos:development:") -> None:
        self._prefix = prefix
        self._degraded = False
        self._client: Any = redis.Redis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=2.0,
            socket_timeout=2.0,
        )

    @property
    def backend_name(self) -> str:
        return "redis"

    @property
    def degraded(self) -> bool:
        return self._degraded

    def _k(self, key: str) -> str:
        return key if key.startswith(self._prefix) else f"{self._prefix}{key}"

    def ping(self) -> bool:
        try:
            ok = bool(self._client.ping())
            self._degraded = not ok
            return ok
        except redis.RedisError as exc:
            self._degraded = True
            logger.warning("Redis ping failed; entering degraded mode: %s", exc)
            return False

    def get(self, key: str) -> str | None:
        try:
            value = self._client.get(self._k(key))
            self._degraded = False
            return str(value) if value is not None else None
        except redis.RedisError as exc:
            self._degraded = True
            logger.warning("Redis get failed for %s: %s", key, exc)
            return None

    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        if ttl_seconds <= 0:
            raise ValueError("Every Redis key must have a positive TTL (Part E4).")
        try:
            self._client.set(self._k(key), value, ex=ttl_seconds)
            self._degraded = False
        except redis.RedisError as exc:
            self._degraded = True
            logger.warning("Redis set failed for %s: %s", key, exc)

    def delete(self, key: str) -> None:
        try:
            self._client.delete(self._k(key))
            self._degraded = False
        except redis.RedisError as exc:
            self._degraded = True
            logger.warning("Redis delete failed for %s: %s", key, exc)

    def exists(self, key: str) -> bool:
        try:
            result = bool(self._client.exists(self._k(key)))
            self._degraded = False
            return result
        except redis.RedisError as exc:
            self._degraded = True
            logger.warning("Redis exists failed for %s: %s", key, exc)
            return False

    def flush(self) -> None:
        """Delete only keys under this environment's prefix."""
        try:
            keys = list(self._client.scan_iter(match=f"{self._prefix}*"))
            if keys:
                self._client.delete(*keys)
            self._degraded = False
        except redis.RedisError as exc:
            self._degraded = True
            logger.warning("Redis flush failed: %s", exc)

    def acquire_lock(self, name: str, owner: str, ttl_seconds: int) -> bool:
        if ttl_seconds <= 0:
            raise ValueError("Lock TTL must be positive.")
        try:
            acquired = self._client.set(
                self._k(f"lock:{name}"), owner, nx=True, ex=ttl_seconds
            )
            self._degraded = False
            return bool(acquired)
        except redis.RedisError as exc:
            self._degraded = True
            logger.warning("Redis lock acquire failed for %s; refusing lock: %s", name, exc)
            return False

    def release_lock(self, name: str, owner: str) -> bool:
        try:
            released = self._client.eval(_RELEASE_LOCK_LUA, 1, self._k(f"lock:{name}"), owner)
            self._degraded = False
            return bool(released)
        except redis.RedisError as exc:
            self._degraded = True
            logger.warning("Redis lock release failed for %s: %s", name, exc)
            return False

    def allow_rate_limit(self, bucket: str, limit: int, window_seconds: int) -> bool:
        full_key = self._k(f"rl:{bucket}")
        try:
            pipe = self._client.pipeline()
            now_ms = int(time.time() * 1000)
            cutoff_ms = now_ms - window_seconds * 1000
            pipe.zremrangebyscore(full_key, 0, cutoff_ms)
            pipe.zcard(full_key)
            pipe.zadd(full_key, {f"{now_ms}-{time.monotonic_ns()}": now_ms})
            pipe.expire(full_key, max(1, window_seconds))
            results = pipe.execute()
            self._degraded = False
            return int(results[1]) < limit
        except redis.RedisError as exc:
            self._degraded = True
            logger.warning("Redis rate-limit check failed for %s: %s", bucket, exc)
            return False

    def set_cooldown(self, provider_id: str, seconds: int) -> None:
        self.set(f"cooldown:{provider_id}", "1", ttl_seconds=max(1, seconds))

    def is_cooling_down(self, provider_id: str) -> bool:
        return self.exists(f"cooldown:{provider_id}")
