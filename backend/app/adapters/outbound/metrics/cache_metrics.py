"""Bounded cache counters and a read-only Redis INFO snapshot for each scrape."""

import time

from prometheus_client import CollectorRegistry, Counter, generate_latest
from prometheus_client.core import CounterMetricFamily, GaugeMetricFamily
from redis.exceptions import RedisError


READS = Counter("portfolio_cache_reads_total", "Logical public query-cache reads.", ["result"])
ERRORS = Counter("portfolio_cache_errors_total", "Redis operation failures.", ["operation"])
INVALIDATIONS = Counter("portfolio_cache_invalidations_total", "Successfully delivered namespace invalidations.")
for result in ("hit", "miss", "bypass"):
    READS.labels(result)
for operation in ("read", "fill", "invalidate", "synchronize"):
    ERRORS.labels(operation)


class RedisSnapshot:
    def __init__(self, configured, info, elapsed):
        self.configured, self.info, self.elapsed = configured, info, elapsed

    def collect(self):
        yield GaugeMetricFamily("portfolio_redis_configured", "Redis is configured.", value=int(self.configured))
        yield GaugeMetricFamily("portfolio_redis_up", "The latest Redis INFO request succeeded.", value=int(self.info is not None))
        yield GaugeMetricFamily("portfolio_redis_scrape_seconds", "Time spent retrieving Redis INFO.", value=self.elapsed)
        if self.info is None:
            return
        gauges = {
            "memory_used_bytes": "used_memory", "memory_rss_bytes": "used_memory_rss",
            "memory_limit_bytes": "maxmemory", "connected_clients": "connected_clients",
            "blocked_clients": "blocked_clients", "uptime_seconds": "uptime_in_seconds",
        }
        counters = {
            "commands": "total_commands_processed", "evictions": "evicted_keys",
            "expired_keys": "expired_keys", "rejected_connections": "rejected_connections",
            "keyspace_hits": "keyspace_hits", "keyspace_misses": "keyspace_misses",
            "network_input_bytes": "total_net_input_bytes", "network_output_bytes": "total_net_output_bytes",
            "cpu_user_seconds": "used_cpu_user", "cpu_system_seconds": "used_cpu_sys",
        }
        for mapping, family in ((gauges, GaugeMetricFamily), (counters, CounterMetricFamily)):
            for name, key in mapping.items():
                value = self.info.get(key)
                if isinstance(value, (int, float)):
                    yield family("portfolio_redis_" + name, "Redis INFO " + key + ".", value=value)
        yield GaugeMetricFamily("portfolio_redis_keys", "Keys across Redis databases, including old namespaces awaiting expiry.",
                               value=sum(v.get("keys", 0) for k, v in self.info.items() if k.startswith("db") and isinstance(v, dict)))


async def redis_metrics(cache):
    """Keep server-wide gauges outside multiprocess files to avoid double counting.

    INFO uses the existing bounded async Redis client; no DB query, new network
    listener, key scan, cache mutation, or credentials in metric labels.
    """
    started = time.monotonic()
    info = None
    if cache is not None:
        try:
            info = await cache.redis.info()
        except (RedisError, OSError):
            pass
    registry = CollectorRegistry()
    registry.register(RedisSnapshot(cache is not None, info, time.monotonic() - started))
    return generate_latest(registry)
