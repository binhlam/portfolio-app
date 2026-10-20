import json

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.adapters.outbound.metrics.request_timing import (
    CURRENT,
    RequestTimingMiddleware,
    record,
)


@pytest.mark.asyncio
async def test_correlation_stage_logging_and_secret_exclusion(caplog):
    app = FastAPI()

    @app.get("/api/items/{item_id}")
    async def item(item_id: str):
        record("db_sql", .012)
        return {"item": item_id}

    app.add_middleware(RequestTimingMiddleware)
    rid = "a" * 32
    with caplog.at_level("INFO", logger="portfolio.request"):
        async with AsyncClient(transport=ASGITransport(app), base_url="http://test") as client:
            response = await client.get("/api/items/private-value?secret=hidden", headers={
                "X-Request-ID": rid, "Cookie": "secret=do-not-log", "X-Load-Test-Run": "read-20",
            })
    assert response.headers["x-request-id"] == rid
    event = json.loads(caplog.records[-1].message)
    assert event["route"] == "/api/items/{item_id}"
    assert event["stages"]["db_sql"]["total_ms"] == 12
    assert event["run_id"] == "read-20"
    assert all(value not in caplog.text for value in ("private-value", "hidden", "do-not-log"))
    assert CURRENT.get() is None


@pytest.mark.asyncio
async def test_bad_ids_are_replaced_and_failed_requests_release_context(caplog):
    app = FastAPI()

    @app.get("/api/fail")
    async def fail():
        raise ValueError("private failure")

    app.add_middleware(RequestTimingMiddleware)
    with caplog.at_level("INFO", logger="portfolio.request"):
        async with AsyncClient(transport=ASGITransport(app), base_url="http://test") as client:
            with pytest.raises(ValueError):
                await client.get("/api/fail", headers={"X-Request-ID": "bad", "X-Load-Test-Run": "bad!"})
    event = json.loads(caplog.records[-1].message)
    assert len(event["request_id"]) == 32
    assert event["request_id"] != "bad"
    assert event["status"] == 500 and event["run_id"] == ""
    assert CURRENT.get() is None
