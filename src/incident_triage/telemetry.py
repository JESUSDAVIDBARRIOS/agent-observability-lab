"""OpenTelemetry setup and content-safe span helpers.

The app intentionally records operational metadata only. It never attaches
incident text, model prompts/completions, tool arguments, or tool results.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Iterator

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import Span, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter, SimpleSpanProcessor
from opentelemetry.trace import Status, StatusCode


_provider: TracerProvider | None = None
_tracer = None


def configure_telemetry() -> None:
    """Install one provider; exporters can be combined with ``OTEL_EXPORTER``."""
    global _provider, _tracer
    if _provider is not None:
        return

    resource = Resource.create({
        "service.name": os.getenv("OTEL_SERVICE_NAME", "incident-triage-agent"),
        "service.namespace": "agent-observability-lab",
        "service.version": "0.1.0",
    })
    provider = TracerProvider(resource=resource)
    mode = os.getenv("OTEL_EXPORTER", "console").strip().lower()

    if mode in {"console", "both"}:
        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
    if mode in {"otlp", "both"}:
        endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4318/v1/traces")
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))

    # Direct LangSmith fan-out is deliberately separate from the local OTLP
    # target, so Jaeger and LangSmith can receive the same redacted spans.
    api_key = os.getenv("LANGSMITH_API_KEY")
    langsmith_endpoint = os.getenv("LANGSMITH_OTLP_ENDPOINT")
    if api_key and langsmith_endpoint:
        exporter = OTLPSpanExporter(
            endpoint=langsmith_endpoint,
            headers={
                "x-api-key": api_key,
                "Langsmith-Project": os.getenv("LANGSMITH_PROJECT", "incident-triage-observability"),
            },
        )
        provider.add_span_processor(BatchSpanProcessor(exporter))

    trace.set_tracer_provider(provider)
    _provider = provider
    _tracer = trace.get_tracer("incident_triage")


def tracer():
    configure_telemetry()
    return _tracer


def finish_telemetry() -> None:
    """Flush spans before CLI exit so short demos export reliably."""
    if _provider is not None:
        _provider.force_flush(timeout_millis=5000)


@contextmanager
def span(name: str, *, kind: str, attributes: dict[str, str | int | float | bool] | None = None) -> Iterator[Span]:
    """Create a span with a LangSmith span kind and safe scalar attributes."""
    with tracer().start_as_current_span(name) as current:
        current.set_attribute("langsmith.span.kind", kind)
        current.set_attribute("app.redaction.applied", True)
        if attributes:
            for key, value in attributes.items():
                current.set_attribute(key, value)
        try:
            yield current
        except Exception as exc:
            current.set_status(Status(StatusCode.ERROR, type(exc).__name__))
            current.set_attribute("error.type", type(exc).__name__)
            # Exception text can contain user data; record only the class.
            current.add_event("exception", {"exception.type": type(exc).__name__})
            raise
