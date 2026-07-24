"""Application configuration.

Every value here is sourced from an environment variable so that nothing
sensitive (API keys) and nothing environment-specific (pricing, endpoints)
is baked into the code. See `.env.example` for the full list with
placeholder values.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


def _get_float(name: str, default: float) -> float:
    """Read a float env var, falling back to a documented default."""
    raw = os.getenv(name)
    return float(raw) if raw not in (None, "") else default


@dataclass(frozen=True)
class Settings:
    """Immutable snapshot of runtime configuration.

    Loaded once at startup via `Settings.load()`. Keeping this in one place
    makes it obvious to a reviewer exactly which knobs exist and where their
    values come from.
    """

    # --- Anthropic API ---
    anthropic_api_key: str
    anthropic_model: str
    max_tokens: int

    # --- Cost estimation (USD per 1K tokens) ---
    # These are ESTIMATES. Real pricing changes over time, so both rates are
    # configurable rather than hardcoded magic numbers. Defaults below reflect
    # public Claude Sonnet pricing at build time and are clearly labeled as
    # estimates in the API response and dashboards.
    input_cost_per_1k: float
    output_cost_per_1k: float

    # --- Service Level Objective ---
    # A request is considered "within SLO" if it completes faster than this.
    # Used to drive the error-budget / SLO dashboard panel.
    slo_latency_ms: float

    # --- OpenTelemetry ---
    otlp_endpoint: str
    service_name: str

    @staticmethod
    def load() -> "Settings":
        """Build a Settings instance from the current environment."""
        return Settings(
            anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", ""),
            anthropic_model=os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-5"),
            max_tokens=int(os.getenv("ANTHROPIC_MAX_TOKENS", "1024")),
            input_cost_per_1k=_get_float("INPUT_COST_PER_1K", 0.003),
            output_cost_per_1k=_get_float("OUTPUT_COST_PER_1K", 0.015),
            slo_latency_ms=_get_float("SLO_LATENCY_MS", 2000.0),
            otlp_endpoint=os.getenv(
                "OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317"
            ),
            service_name=os.getenv("OTEL_SERVICE_NAME", "ai-service"),
        )
