"""Cache abstraction: in-memory TTL by default, Redis when RAG_REDIS_URL set."""
import time
from typing import Any


class MemoryCache:
    def __init__(self) -> None:
        self._data: dict[str, tuple[float, Any]] = {}
    async def get(self, key: str):
        item = self._data.get(key)
        if item and item[0] > time.time():
            return item[1]
        self._data.pop(key, None)
        return None
    async def set(self, key: str, value: Any, ttl: int = 300) -> None:
        self._data[key] = (time.time() + ttl, value)

class RedisCache:
    """Drop-in using redis.asyncio (pip install redis)."""
    def __init__(self, url: str) -> None:
        self.url = url
        self._client = None
    async def _redis(self):
        if self._client is None:
            import redis.asyncio as aioredis
            self._client = aioredis.from_url(self.url, decode_responses=True)
        return self._client
    async def get(self, key: str):
        return await (await self._redis()).get(key)
    async def set(self, key: str, value: Any, ttl: int = 300) -> None:
        await (await self._redis()).set(key, value, ex=ttl)

def get_cache(redis_url: str):
    return RedisCache(redis_url) if redis_url else MemoryCache()
