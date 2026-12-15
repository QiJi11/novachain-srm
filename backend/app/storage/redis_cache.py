"""Redis TTL cache & sliding-window rate limiter with zero-dependency in-memory fallback."""

from __future__ import annotations

import json
import threading
import time
from collections import defaultdict, deque
from typing import Any


class CacheAndRateLimiter:
    """Uses Redis when configured and reachable; otherwise degrades cleanly to in-memory TTL/window."""

    def __init__(self, redis_url: str = "", default_ttl_sec: int = 300) -> None:
        self.default_ttl_sec = default_ttl_sec
        self._client: Any = None
        self.backend_type = "memory_fallback"
        self._lock = threading.Lock()
        self._mem_cache: dict[str, tuple[float, str]] = {}
        self._rate_buckets: dict[str, deque[float]] = defaultdict(deque)

        if redis_url.strip():
            try:
                import redis  # type: ignore[import-not-found]

                client = redis.Redis.from_url(redis_url, decode_responses=True, socket_timeout=1.5)
                client.ping()
                self._client = client
                self.backend_type = "redis"
            except Exception:
                self._client = None
                self.backend_type = "memory_fallback"

    def get_json(self, key: str) -> Any | None:
        if self._client is not None:
            raw = self._client.get(key)
            return json.loads(raw) if raw is not None else None
        now = time.monotonic()
        with self._lock:
            entry = self._mem_cache.get(key)
            if not entry:
                return None
            expires_at, raw = entry
            if now >= expires_at:
                del self._mem_cache[key]
                return None
            return json.loads(raw)

    def set_json(self, key: str, value: Any, ttl_sec: int | None = None) -> None:
        ttl = ttl_sec or self.default_ttl_sec
        serialized = json.dumps(value, ensure_ascii=False)
        if self._client is not None:
            self._client.setex(key, ttl, serialized)
            return
        with self._lock:
            self._mem_cache[key] = (time.monotonic() + ttl, serialized)

    def allow_request(self, client_key: str, limit: int, window_sec: int = 60) -> tuple[bool, int]:
        """Check sliding-window rate limit; returns (allowed, remaining)."""
        now = time.time()
        if self._client is not None:
            redis_key = f"qf:rl:{client_key}"
            pipe = self._client.pipeline()
            pipe.zremrangebyscore(redis_key, 0, now - window_sec)
            pipe.zadd(redis_key, {f"{now:.6f}": now})
            pipe.zcard(redis_key)
            pipe.expire(redis_key, window_sec)
            _, _, count, _ = pipe.execute()
            allowed = int(count) <= limit
            return allowed, max(0, limit - int(count))

        with self._lock:
            bucket = self._rate_buckets[client_key]
            cutoff = now - window_sec
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                return False, 0
            bucket.append(now)
            return True, max(0, limit - len(bucket))
