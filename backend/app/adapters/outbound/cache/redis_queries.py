"""One shared Redis namespace; hits never read PostgreSQL metadata.

An opaque Redis token fences in-flight fills. It is not a database version.
Old namespaces expire naturally and remain subject to Redis memory eviction.
"""

import asyncio
import hashlib
import logging
from contextlib import suppress
from uuid import uuid4

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text

from app.adapters.outbound.metrics.cache_metrics import ERRORS, INVALIDATIONS, READS

READ = """
local epoch = redis.call('GET', KEYS[1])
if not epoch then epoch = ARGV[1]; redis.call('SET', KEYS[1], epoch) end
return {epoch, redis.call('GET', KEYS[1] .. ':' .. epoch .. ':' .. ARGV[2])}
"""
FILL = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
  return redis.call('SET', KEYS[1] .. ':' .. ARGV[1] .. ':' .. ARGV[2], ARGV[3], 'EX', ARGV[4])
end
return false
"""
INVALIDATE = """
redis.call('SET', KEYS[1], ARGV[1])
redis.call('PUBLISH', KEYS[1] .. ':events', ARGV[1])
return 1
"""
LOGGER = logging.getLogger(__name__)


class RedisQueries:
    def __init__(self, url, engine, ttl=28800, prefix="portfolio:public:v1", max_bytes=2097152):
        self.redis = Redis.from_url(
            url,
            decode_responses=True,
            socket_connect_timeout=0.3,
            socket_timeout=0.5,
            max_connections=100,
        )
        self.engine, self.ttl, self.prefix = engine, ttl, prefix
        self.max_bytes = max_bytes
        self.listeners = set()
        self.tasks = []
        # Bounded striped locks coalesce same-worker misses without unbounded key state.
        self.locks = [asyncio.Lock() for _ in range(128)]
        self.hits = self.misses = self.bypasses = 0

    async def read(self, key, load):
        digest = hashlib.sha256(key.encode()).hexdigest()
        try:
            epoch, value = await self.redis.eval(READ, 1, self.prefix, uuid4().hex, digest)
            if value is not None:
                self.hits += 1
                READS.labels("hit").inc()
                return value
            async with self.locks[int(digest[:4], 16) % len(self.locks)]:
                epoch, value = await self.redis.eval(READ, 1, self.prefix, uuid4().hex, digest)
                if value is not None:
                    self.hits += 1
                    READS.labels("hit").inc()
                    return value
                self.misses += 1
                READS.labels("miss").inc()
                value = await load()
                if len(value.encode()) <= self.max_bytes:
                    # A late reader may return its snapshot but cannot repopulate a new namespace.
                    try:
                        await self.redis.eval(FILL, 1, self.prefix, epoch, digest, value, self.ttl)
                    except (RedisError, OSError):
                        self.bypasses += 1
                        ERRORS.labels("fill").inc()
                return value
        except (RedisError, OSError):
            self.bypasses += 1
            READS.labels("bypass").inc()
            ERRORS.labels("read").inc()
            return await load()

    async def invalidate(self):
        await self.redis.eval(INVALIDATE, 1, self.prefix, uuid4().hex)
        INVALIDATIONS.inc()

    async def synchronize(self):
        """Drain committed invalidations; failed delivery stays durable for retry."""
        try:
            async with self.engine.begin() as connection:
                ids = list(
                    (
                        await connection.execute(
                            text(
                                "SELECT id FROM cache_invalidations ORDER BY id LIMIT 100 FOR UPDATE SKIP LOCKED"
                            )
                        )
                    ).scalars()
                )
                if ids:
                    await self.invalidate()
                    await connection.execute(
                        text("DELETE FROM cache_invalidations WHERE id = ANY(:ids)"), {"ids": ids}
                    )
        except (RedisError, OSError):
            ERRORS.labels("invalidate").inc()
            LOGGER.warning("Cache invalidation deferred; durable retry is pending")
        except Exception:
            ERRORS.labels("synchronize").inc()
            LOGGER.exception("Cache invalidation worker failed")

    async def _retry(self):
        while True:
            await self.synchronize()
            await asyncio.sleep(2)

    async def _listen(self):
        while True:
            try:
                async with self.redis.pubsub() as subscriber:
                    await subscriber.subscribe(self.prefix + ":events")
                    # Reconnect also prompts clients to recheck their displayed snapshot.
                    self._broadcast("reconnect")
                    while True:
                        msg = await subscriber.get_message(
                            ignore_subscribe_messages=True, timeout=1
                        )
                        if msg:
                            self._broadcast(msg["data"])
                        await asyncio.sleep(0.01)
            except (RedisError, OSError):
                await asyncio.sleep(1)

    def _broadcast(self, token):
        for queue in tuple(self.listeners):
            if queue.full():
                queue.get_nowait()
            queue.put_nowait(token)

    async def start(self):
        try:
            await self.invalidate()  # Process restart cannot trust an old restored cache.
        except (RedisError, OSError):
            pass
        self.tasks = [asyncio.create_task(self._retry()), asyncio.create_task(self._listen())]

    async def close(self):
        for task in self.tasks:
            task.cancel()
        for task in self.tasks:
            with suppress(asyncio.CancelledError):
                await task
        await self.redis.aclose()
