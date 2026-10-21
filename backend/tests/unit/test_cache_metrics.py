from types import SimpleNamespace
from unittest.mock import AsyncMock

from prometheus_client.parser import text_string_to_metric_families
from redis.exceptions import ConnectionError

from app.adapters.outbound.metrics.cache_metrics import redis_metrics


def samples(payload):
    return {s.name: s.value for f in text_string_to_metric_families(payload.decode()) for s in f.samples}


async def test_redis_outage_keeps_scrape_valid_without_fake_zero_memory():
    cache = SimpleNamespace(redis=SimpleNamespace(info=AsyncMock(side_effect=ConnectionError())))
    result = samples(await redis_metrics(cache))
    assert result["portfolio_redis_configured"] == 1
    assert result["portfolio_redis_up"] == 0
    assert "portfolio_redis_memory_used_bytes" not in result


async def test_snapshot_is_server_wide_not_accumulated_between_scrapes():
    info = {"used_memory": 4096, "maxmemory": 8192, "total_commands_processed": 42,
            "db0": {"keys": 5}, "db1": {"keys": 2}, "redis_version": "7", "sensitive_unused_field": "never-export"}
    cache = SimpleNamespace(redis=SimpleNamespace(info=AsyncMock(return_value=info)))
    for _ in range(2):
        raw = await redis_metrics(cache)
        result = samples(raw)
        assert result["portfolio_redis_up"] == 1
        assert result["portfolio_redis_memory_used_bytes"] == 4096
        assert result["portfolio_redis_commands_total"] == 42
        assert result["portfolio_redis_keys"] == 7
        assert b"never-export" not in raw


async def test_disabled_cache_does_not_attempt_a_connection():
    result = samples(await redis_metrics(None))
    assert result["portfolio_redis_configured"] == result["portfolio_redis_up"] == 0
