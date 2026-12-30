"""Factory for creating the configured cache/coordination backend."""

from __future__ import annotations

from backend.cache.base import CacheBackend
from backend.cache.memory import InMemoryCache
from backend.cache.redis_backend import RedisCache
from backend.core.config import Settings


def build_cache(settings: Settings) -> CacheBackend:
    """Create RedisCache when configured, or InMemoryCache for single-process local mode."""
    settings.validate_startup()
    if settings.redis_url:
        return RedisCache(settings.redis_url, prefix=settings.redis_key_prefix)
    return InMemoryCache(prefix=settings.redis_key_prefix)
