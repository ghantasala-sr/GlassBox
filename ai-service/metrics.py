"""Application metrics.

All custom OpenTelemetry instruments live here in one class so a reviewer can
see the complete metric surface of the service at a glance, understand what
each instrument measures, and see how labels (attributes) are applied
consistently — especially the `scenario` label that powers the side-by-side
"normal vs slow vs fail" dashboard breakdowns.
"""

from __future__ import annotations

from opentelemetry import metrics
from opentelemetry.metrics import Counter, Histogram


class AppMetrics:
    """Container for every custom instrument the service records.

    Instruments are created once at startup and reused per request. Each one
    maps directly to a dashboard panel or alert described in the README.
    """

    def __init__(
        self, deploy_env: str = "local", meter_name: str = "glassbox.ai_service"
    ) -> None:
        # Attached to every metric point (not just the OTel resource) so the
        # dashboard can reliably group/split metrics by environment — local vs
        # production for the exact same code.
        self.deploy_env = deploy_env
        meter = metrics.get_meter(meter_name)

        # Total requests, labeled by scenario + status. The denominator for
        # error-rate and SLO panels.
        self.requests_total: Counter = meter.create_counter(
            name="ai_requests_total",
            description="Total /ask requests handled, by scenario and status.",
            unit="1",
        )

        # End-to-end request latency. A histogram so SigNoz can compute
        # p50/p95/p99 and break them down by scenario.
        self.request_latency_ms: Histogram = meter.create_histogram(
            name="ai_request_latency_ms",
            description="End-to-end /ask latency in milliseconds.",
            unit="ms",
        )

        # Token usage split into input and output so cost drivers are visible.
        self.input_tokens_total: Counter = meter.create_counter(
            name="ai_input_tokens_total",
            description="Cumulative input (prompt) tokens consumed.",
            unit="1",
        )
        self.output_tokens_total: Counter = meter.create_counter(
            name="ai_output_tokens_total",
            description="Cumulative output (completion) tokens generated.",
            unit="1",
        )

        # Accumulating estimated spend, so cost growth is visible over time.
        self.estimated_cost_usd_total: Counter = meter.create_counter(
            name="ai_estimated_cost_usd_total",
            description="Cumulative estimated spend in USD.",
            unit="USD",
        )

        # Errors, labeled by scenario, for the error-rate panel and alert.
        self.request_errors_total: Counter = meter.create_counter(
            name="ai_request_errors_total",
            description="Total failed /ask requests, by scenario.",
            unit="1",
        )

        # Cost attributed to each session_id. Labeling a counter by session_id
        # lets the dashboard rank the most expensive sessions/users — a
        # deliberate metric-design choice, not a default counter.
        self.cost_per_session_usd: Counter = meter.create_counter(
            name="ai_cost_per_session_usd",
            description="Cumulative estimated spend in USD per session_id.",
            unit="USD",
        )

        # SLO numerator: requests that completed within the latency objective.
        # Paired with ai_requests_total to derive an error-budget panel.
        self.requests_under_slo_total: Counter = meter.create_counter(
            name="ai_requests_under_slo_total",
            description="Requests that completed within the latency SLO.",
            unit="1",
        )

    def record_request(
        self,
        *,
        scenario: str,
        status: str,
        latency_ms: float,
        input_tokens: int,
        output_tokens: int,
        estimated_cost_usd: float,
        session_id: str,
        within_slo: bool,
    ) -> None:
        """Record all per-request metrics in one call.

        Centralizing this keeps the request handler readable and guarantees the
        instruments are always updated together with consistent labels.
        """
        # Every metric point carries the environment so panels can split
        # local vs prod; scenario/status/session labels stack on top.
        env = {"deployment.environment": self.deploy_env}
        scenario_attrs = {"scenario": scenario, **env}
        status_attrs = {"scenario": scenario, "status": status, **env}
        session_attrs = {"session_id": session_id, **env}

        self.requests_total.add(1, status_attrs)
        self.request_latency_ms.record(latency_ms, scenario_attrs)
        self.input_tokens_total.add(input_tokens, scenario_attrs)
        self.output_tokens_total.add(output_tokens, scenario_attrs)
        self.estimated_cost_usd_total.add(estimated_cost_usd, scenario_attrs)
        self.cost_per_session_usd.add(estimated_cost_usd, session_attrs)

        if status == "error":
            self.request_errors_total.add(1, scenario_attrs)

        if within_slo:
            self.requests_under_slo_total.add(1, scenario_attrs)
