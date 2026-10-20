"""Request correlation and bounded metrics; never record SQL text or parameters.

Durations overlap: SQL/commit/lock are inside the application span. Pool acquire
includes physical connection creation, but excludes the pool's pre-ping.
"""

import asyncio
import json
import logging
import os
import re
import time
from collections import defaultdict
from contextvars import ContextVar
from uuid import uuid4

from prometheus_client import Gauge, Histogram
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session
from sqlalchemy.pool import AsyncAdaptedQueuePool

BUCKETS = (.001, .005, .01, .025, .05, .1, .25, .5, 1, 2, 5, 10, 30)
STAGES = Histogram(
    "portfolio_stage_seconds", "Nested request stage duration, not additive.",
    ["stage", "method", "route"], buckets=BUCKETS,
)
INFLIGHT = Gauge(
    "portfolio_requests_inflight", "Requests inside ASGI middleware.",
    multiprocess_mode="livesum",
)
POOL_USED = Gauge(
    "portfolio_pool_checked_out", "Checked-out connections across live workers.",
    multiprocess_mode="livesum",
)
LOOP_LAG = Histogram(
    "portfolio_event_loop_lag_seconds", "Event-loop scheduling delay.",
    buckets=(.001, .005, .01, .025, .05, .1, .25, .5, 1, 2, 5),
)
CURRENT = ContextVar("portfolio_request_timing", default=None)
LOGGER = logging.getLogger("portfolio.request")
ID_PATTERN = re.compile(r"[a-f0-9]{32}")
RUN_PATTERN = re.compile(r"[a-zA-Z0-9_-]{1,64}")


def record(stage, seconds):
    context = CURRENT.get()
    if context is None:
        return
    context["stages"][stage].append(max(0.0, seconds))


class RequestTimingMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope.get("path", "").startswith("/api/"):
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers", []))
        supplied = headers.get(b"x-request-id", b"").decode("ascii", errors="ignore")
        request_id = supplied if ID_PATTERN.fullmatch(supplied) else uuid4().hex
        supplied_run = headers.get(b"x-load-test-run", b"").decode("ascii", errors="ignore")
        run_id = supplied_run if RUN_PATTERN.fullmatch(supplied_run) else ""
        context = {"stages": defaultdict(list), "request_id": request_id}
        token = CURRENT.set(context)
        started = time.perf_counter()
        started_epoch = time.time()
        status, response_bytes, header_seconds = 500, 0, None
        INFLIGHT.inc()

        async def timed_send(message):
            nonlocal status, response_bytes, header_seconds
            if message["type"] == "http.response.start":
                status = message["status"]
                header_seconds = time.perf_counter() - started
                original = [
                    (k, v) for k, v in message.get("headers", [])
                    if k.lower() not in {b"x-request-id", b"x-app-header-ms"}
                ]
                message = dict(message, headers=original + [
                    (b"x-request-id", request_id.encode()),
                    (b"x-app-header-ms", f"{header_seconds * 1000:.3f}".encode()),
                ])
            elif message["type"] == "http.response.body":
                response_bytes += len(message.get("body", b""))
            await send(message)

        try:
            await self.app(scope, receive, timed_send)
        finally:
            elapsed = time.perf_counter() - started
            route = getattr(scope.get("route"), "path", "unmatched")
            method = scope.get("method", "OTHER")
            method = method if method in {"GET", "PUT", "POST", "PATCH", "DELETE", "OPTIONS", "HEAD"} else "OTHER"
            record("app", elapsed)
            for stage, values in context["stages"].items():
                for value in values:
                    STAGES.labels(stage, method, route).observe(value)
            LOGGER.info(json.dumps({
                "event": "request_timing", "request_id": request_id, "run_id": run_id,
                "worker_pid": os.getpid(), "started_epoch": started_epoch,
                "method": method, "route": route, "status": status,
                "app_ms": round(elapsed * 1000, 3),
                "header_ms": round(header_seconds * 1000, 3) if header_seconds is not None else None,
                "response_bytes": response_bytes,
                "stages": {
                    stage: {"count": len(values), "total_ms": round(sum(values) * 1000, 3),
                            "max_ms": round(max(values) * 1000, 3)}
                    for stage, values in context["stages"].items()
                },
            }, separators=(",", ":")))
            INFLIGHT.dec()
            CURRENT.reset(token)


class ObservedPool(AsyncAdaptedQueuePool):
    def _do_get(self):
        started = time.perf_counter()
        try:
            return super()._do_get()
        finally:
            record("db_pool_acquire", time.perf_counter() - started)


class ObservedSession(Session):
    pass


class ObservedAsyncSession(AsyncSession):
    sync_session_class = ObservedSession


@event.listens_for(ObservedSession, "before_commit")
def start_commit(session):
    session.info["_timing_commit"] = time.perf_counter()


@event.listens_for(ObservedSession, "after_commit")
def finish_commit(session):
    started = session.info.pop("_timing_commit", None)
    if started is not None:
        record("db_flush_commit", time.perf_counter() - started)


@event.listens_for(ObservedSession, "after_transaction_create")
def start_transaction(session, transaction):
    if transaction.parent is None:
        session.info["_timing_transaction"] = time.perf_counter()


@event.listens_for(ObservedSession, "after_transaction_end")
def finish_transaction(session, transaction):
    if transaction.parent is None:
        started = session.info.pop("_timing_transaction", None)
        session.info.pop("_timing_commit", None)
        if started is not None:
            record("db_transaction", time.perf_counter() - started)


def instrument_engine(engine):
    @event.listens_for(engine.sync_engine, "begin")
    def label_transaction(connection):
        context = CURRENT.get()
        if context is not None:
            # Transaction-local and visible in pg_stat_activity. Covers both
            # Session use and direct engine connections (e.g. health checks).
            connection.execute(
                text("SELECT set_config('application_name', :label, true)"),
                {"label": "portfolio:" + context["request_id"]},
            )

    @event.listens_for(engine.sync_engine, "before_cursor_execute")
    def before_cursor(conn, cursor, statement, parameters, context, executemany):
        context._portfolio_started = time.perf_counter()
        context._portfolio_lock = "pg_advisory_xact_lock" in statement.lower()

    @event.listens_for(engine.sync_engine, "after_cursor_execute")
    def after_cursor(conn, cursor, statement, parameters, context, executemany):
        elapsed = time.perf_counter() - context._portfolio_started
        record("db_sql", elapsed)
        if context._portfolio_lock:
            record("db_advisory_lock", elapsed)

    @event.listens_for(engine.sync_engine, "handle_error")
    def query_error(context):
        execution = context.execution_context
        if execution is not None and hasattr(execution, "_portfolio_started"):
            record("db_sql_error", time.perf_counter() - execution._portfolio_started)

    @event.listens_for(engine.sync_engine, "checkout")
    def checkout(*args):
        POOL_USED.inc()

    @event.listens_for(engine.sync_engine, "checkin")
    def checkin(*args):
        POOL_USED.dec()


async def observe_event_loop():
    interval = .1
    while True:
        started = time.perf_counter()
        await asyncio.sleep(interval)
        LOOP_LAG.observe(max(0, time.perf_counter() - started - interval))
