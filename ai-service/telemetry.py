"""OpenTelemetry setup for Glassbox.

This module wires up all three telemetry pillars — traces, metrics, and logs —
and exports them over OTLP to a self-hosted SigNoz instance.

Design choice: we configure the OpenTelemetry SDK *explicitly* here rather than
relying on a single "magic" auto-instrumentation entrypoint. FastAPI request
spans are auto-instrumented (that part is genuinely boilerplate), but the
providers, exporters, and resource are all set up in plain sight so a reviewer
can see exactly what is being collected and where it goes.
"""

from __future__ import annotations

from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.grpc._log_exporter import (
    OTLPLogExporter,
)
from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import (
    OTLPMetricExporter,
)
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
    OTLPSpanExporter,
)
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from config import Settings


def configure_telemetry(settings: Settings) -> LoggerProvider:
    """Configure global trace, metric, and log providers exporting to SigNoz.

    Returns the LoggerProvider so the logging module can attach a handler to it.
    Called exactly once at application startup.
    """
    # A Resource describes *what* is emitting telemetry. SigNoz uses
    # `service.name` to group all signals from this app under one service.
    # `deployment.environment` is the OpenTelemetry semantic convention for
    # "which environment is this?". Putting it on the Resource stamps it onto
    # every trace, metric, and log this process emits, so local and production
    # signals land in the same SigNoz instance and can be filtered/compared by
    # environment. Value comes from the DEPLOY_ENV env var.
    resource = Resource.create(
        {
            "service.name": settings.service_name,
            "service.namespace": "glassbox",
            "deployment.environment": settings.deploy_env,
        }
    )

    _configure_traces(resource, settings.otlp_endpoint)
    _configure_metrics(resource, settings.otlp_endpoint)
    return _configure_logs(resource, settings.otlp_endpoint)


def _configure_traces(resource: Resource, endpoint: str) -> None:
    """Set up the tracer provider with an OTLP span exporter."""
    provider = TracerProvider(resource=resource)
    # BatchSpanProcessor buffers spans and ships them in the background so the
    # request path is never blocked on the network.
    provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint))
    )
    trace.set_tracer_provider(provider)


def _configure_metrics(resource: Resource, endpoint: str) -> None:
    """Set up the meter provider with a periodic OTLP metric exporter."""
    reader = PeriodicExportingMetricReader(
        OTLPMetricExporter(endpoint=endpoint)
    )
    provider = MeterProvider(resource=resource, metric_readers=[reader])
    metrics.set_meter_provider(provider)


def _configure_logs(resource: Resource, endpoint: str) -> LoggerProvider:
    """Set up the logger provider with an OTLP log exporter.

    This is what lets a log line shipped to SigNoz carry its trace_id/span_id,
    enabling the click-from-trace-to-log correlation the demo relies on.
    """
    provider = LoggerProvider(resource=resource)
    provider.add_log_record_processor(
        BatchLogRecordProcessor(OTLPLogExporter(endpoint=endpoint))
    )
    return provider


def build_otel_logging_handler(provider: LoggerProvider) -> LoggingHandler:
    """Create a stdlib-logging handler that forwards records to SigNoz via OTLP.

    Attaching this to the root logger means every structured log line is both
    printed to stdout (for `docker logs`) and shipped to SigNoz with automatic
    trace context injection.
    """
    return LoggingHandler(logger_provider=provider)
