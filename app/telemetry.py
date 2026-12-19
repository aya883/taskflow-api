"""Telemetry setup: structured JSON logs, OpenTelemetry tracing and Prometheus metrics."""

import json
import logging
import os
import sys

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import Counter, Gauge, Histogram

SERVICE = os.getenv("SERVICE_NAME", "taskflow-api")
VERSION = os.getenv("APP_VERSION", "dev")


class JsonFormatter(logging.Formatter):
    """Logs: one JSON object per line, correlated with the active trace."""

    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "service": SERVICE,
            "msg": record.getMessage(),
        }
        ctx = trace.get_current_span().get_span_context()
        if ctx.is_valid:
            entry["trace_id"], entry["span_id"] = f"{ctx.trace_id:032x}", f"{ctx.span_id:016x}"
        entry.update(getattr(record, "fields", {}))
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry)


log = logging.getLogger(SERVICE)
log.addHandler(logging.StreamHandler(sys.stdout))
log.handlers[0].setFormatter(JsonFormatter())
log.setLevel(os.getenv("LOG_LEVEL", "INFO"))

# Tracing: OpenTelemetry spans, exported over OTLP (to Jaeger) when an endpoint is configured.
provider = TracerProvider(resource=Resource.create({"service.name": SERVICE, "service.version": VERSION}))
if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
trace.set_tracer_provider(provider)
tracer = trace.get_tracer(SERVICE)

# Metrics: RED (Rate, Errors, Duration) + a business gauge.
REQUESTS = Counter("http_requests_total", "HTTP requests", ["method", "route", "status"])
LATENCY = Histogram(
    "http_request_duration_seconds",
    "Request latency",
    ["method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5),
)
IN_FLIGHT = Gauge("http_requests_in_flight", "Requests currently being served")
TASKS = Gauge("taskflow_tasks", "Tasks currently stored", ["done"])
