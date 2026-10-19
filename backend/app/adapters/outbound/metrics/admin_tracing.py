"""Real execution spans exported as redacted JSON, without prompts or model thoughts."""

import asyncio
import json
import logging

from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult
from opentelemetry.trace import Status, StatusCode

logger = logging.getLogger("admin.telemetry")


class RedactedSpanExporter(SpanExporter):
    def export(self, spans):
        for span in spans:
            logger.info(
                json.dumps(
                    {
                        "event": "admin_span",
                        "trace_id": f"{span.context.trace_id:032x}",
                        "span_id": f"{span.context.span_id:016x}",
                        "name": span.name,
                        "status": span.status.status_code.name,
                        "duration_ms": (span.end_time - span.start_time) / 1000000,
                        "attributes": dict(span.attributes or {}),
                    }
                )
            )
        return SpanExportResult.SUCCESS

    def shutdown(self):
        pass


def create_admin_tracer():
    provider = TracerProvider(resource=Resource.create({"service.name": "portfolio-admin"}))
    provider.add_span_processor(SimpleSpanProcessor(RedactedSpanExporter()))
    return provider, provider.get_tracer("portfolio.admin", "1.0")


class TracedAdminAgent:
    def __init__(self, agent, tracer):
        self.agent = agent
        self.tracer = tracer

    @property
    def model(self):
        return self.agent.model

    @model.setter
    def model(self, value):
        self.agent.model = value

    async def execute(self, **kwargs):
        with self.tracer.start_as_current_span(
            "admin.prepare", record_exception=False, set_status_on_exception=False
        ) as span:
            trace_id = f"{span.get_span_context().trace_id:032x}"
            try:
                async with asyncio.timeout(150):
                    result = await self.agent.execute(**kwargs)
                span.set_attribute("admin.request_id", result["trace_id"])
                span.set_attribute("admin.proposal_id", result["proposal"]["id"])
                span.set_attribute("admin.revision", result["proposal"]["revision"])
                span.set_attribute("admin.tool_count", len(result["steps"]))
                span.set_status(Status(StatusCode.OK))
                result["trace_id"] = trace_id
                return result
            except Exception as exc:
                span.set_status(Status(StatusCode.ERROR))
                if hasattr(exc, "trace_id"):
                    exc.trace_id = trace_id
                raise

    async def revise(self, *args, **kwargs):
        with self.tracer.start_as_current_span(
            "admin.revise_fields", record_exception=False, set_status_on_exception=False
        ) as span:
            try:
                result = await self.agent.revise(*args, **kwargs)
                span.set_status(Status(StatusCode.OK))
                return result
            except Exception as exc:
                span.set_status(Status(StatusCode.ERROR))
                if hasattr(exc, "trace_id"):
                    exc.trace_id = f"{span.get_span_context().trace_id:032x}"
                raise


class TracedAdminGateway:
    def __init__(self, gateway, tracer):
        self.gateway = gateway
        self.tracer = tracer

    async def discover(self):
        return await self.gateway.discover()

    async def call(self, name, arguments):
        with self.tracer.start_as_current_span(
            "admin.tool.prepare",
            attributes={"admin.tool.name": name},
            record_exception=False,
            set_status_on_exception=False,
        ) as span:
            try:
                result = await self.gateway.call(name, arguments)
                span.set_status(Status(StatusCode.OK))
                return result
            except Exception:
                span.set_status(Status(StatusCode.ERROR))
                raise
