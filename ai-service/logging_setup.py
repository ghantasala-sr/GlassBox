"""Structured JSON logging with trace correlation.

Every request emits a single structured JSON log line. Two things make these
logs valuable in SigNoz:

1. They are JSON, not free text — so every field is queryable.
2. They carry the active `trace_id` and `span_id` — so clicking a trace in
   SigNoz jumps straight to the matching log line (cross-signal correlation).

We deliberately never log full user questions or secrets: only an ~80-char
preview of the question is stored.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from opentelemetry import trace

QUESTION_PREVIEW_CHARS = 80

# The attributes present on every LogRecord by default. Anything *else* found on
# a record is a custom structured field the caller attached via `extra={...}`.
# Capturing this set from a blank record keeps it correct across Python
# versions (e.g. `taskName` only exists on 3.12+).
_RESERVED_KEYS = set(vars(logging.makeLogRecord({}))) | {
    "message",
    "asctime",
    "taskName",
}


class JsonFormatter(logging.Formatter):
    """Format log records as single-line JSON with trace context injected.

    Callers attach structured fields as flat scalar values via
    `logger.info(msg, extra={"status": "ok", "latency_ms": 12.3, ...})`. Those
    scalars serve double duty: this formatter merges them into the stdout JSON,
    and the OpenTelemetry logging handler maps each one to a queryable log
    attribute in SigNoz — which is what powers the log-based alert. Scalars
    (not a nested dict) are required for the OTel side to accept them.
    """

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # Inject the current trace/span IDs (formatted as the hex strings
        # SigNoz displays) so logs and traces line up exactly.
        span = trace.get_current_span()
        ctx = span.get_span_context()
        if ctx.is_valid:
            payload["trace_id"] = trace.format_trace_id(ctx.trace_id)
            payload["span_id"] = trace.format_span_id(ctx.span_id)

        # Merge the caller's custom scalar fields.
        for key, value in record.__dict__.items():
            if key not in _RESERVED_KEYS and not key.startswith("_"):
                payload[key] = value

        return json.dumps(payload, default=str)


def configure_logging(otel_handler: logging.Handler | None = None) -> None:
    """Route the root logger through the JSON formatter and, optionally, OTLP.

    - A stdout handler emits JSON so `docker logs` and any log collector see
      structured output.
    - The OTel handler (when provided) ships the same records to SigNoz over
      OTLP with trace context, enabling log-based alerts and correlation.
    """
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    # Clear default handlers so we don't double-log in plain text.
    root.handlers.clear()

    stdout_handler = logging.StreamHandler()
    stdout_handler.setFormatter(JsonFormatter())
    root.addHandler(stdout_handler)

    if otel_handler is not None:
        root.addHandler(otel_handler)

    # Quiet noisy third-party loggers so the request logs stay readable.
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


def question_preview(question: str) -> str:
    """Return a privacy-preserving preview of the user's question.

    Only the first ~80 characters are ever logged — never the full content.
    """
    preview = question[:QUESTION_PREVIEW_CHARS]
    if len(question) > QUESTION_PREVIEW_CHARS:
        preview += "..."
    return preview
