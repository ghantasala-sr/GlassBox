"""Application configuration.

Every value here is sourced from an environment variable so that nothing
sensitive and nothing environment-specific (pricing, endpoints) is baked into
the code. See `.env.example` for the full list with placeholder values.

The LLM is Google's Gemini, called through Vertex AI. That choice is
deliberate: in production on GCP, Vertex authenticates via Application Default
Credentials (the VM's service account), so there is no API key to store,
rotate, or leak — the credential is the infrastructure. Locally, `gcloud auth
application-default login` provides the same ADC. Gemini Flash is also a
first-party Google model with very low per-token cost, which keeps the demo
essentially free.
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

    # --- Google Vertex AI (how we reach Gemini) ---
    # No API key: authentication is GCP Application Default Credentials.
    gcp_project_id: str
    # A region where the model is served (e.g. "us-central1"); "global" also works.
    gemini_location: str
    # Gemini model ID (e.g. "gemini-2.5-flash").
    gemini_model: str
    max_tokens: int
    # Gemini "thinking" budget in tokens. 0 disables thinking for lower latency
    # (recommended for a snappy Q&A demo); a positive value enables it.
    gemini_thinking_budget: int

    # --- Cost estimation (USD per 1K tokens) ---
    # These are ESTIMATES. Real pricing changes over time and Gemini-on-Vertex
    # is billed by Google, so both rates are configurable rather than hardcoded
    # magic numbers. Defaults reflect public Gemini 2.5 Flash pricing at build
    # time and are clearly labeled as estimates in the API response and
    # dashboards.
    input_cost_per_1k: float
    output_cost_per_1k: float

    # --- Service Level Objective ---
    # A request is considered "within SLO" if it completes faster than this.
    # Used to drive the error-budget / SLO dashboard panel.
    slo_latency_ms: float

    # --- OpenTelemetry ---
    otlp_endpoint: str
    service_name: str
    # Which deployment this is: "local" or "production". Tagged onto every
    # signal as the `deployment.environment` resource attribute so the exact
    # same code running locally and in production can be filtered and compared
    # side by side in one SigNoz instance — the core of the demo.
    deploy_env: str

    @staticmethod
    def load() -> "Settings":
        """Build a Settings instance from the current environment."""
        return Settings(
            gcp_project_id=os.getenv("GCP_PROJECT_ID", ""),
            gemini_location=os.getenv("GEMINI_LOCATION", "us-central1"),
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            max_tokens=int(os.getenv("GEMINI_MAX_TOKENS", "1024")),
            gemini_thinking_budget=int(os.getenv("GEMINI_THINKING_BUDGET", "0")),
            input_cost_per_1k=_get_float("INPUT_COST_PER_1K", 0.0003),
            output_cost_per_1k=_get_float("OUTPUT_COST_PER_1K", 0.0025),
            slo_latency_ms=_get_float("SLO_LATENCY_MS", 2000.0),
            otlp_endpoint=os.getenv(
                "OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317"
            ),
            service_name=os.getenv("OTEL_SERVICE_NAME", "ai-service"),
            deploy_env=os.getenv("DEPLOY_ENV", "local"),
        )
