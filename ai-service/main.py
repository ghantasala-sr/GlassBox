"""Glassbox AI Q&A service.

A single, deliberately small FastAPI app that answers questions with Claude and
is instrumented so deeply that every request is fully explainable in SigNoz:

    trace  -> what happened, step by step, and how long each step took
    metric -> aggregate rate / latency / cost / error / SLO trends
    log    -> a structured, trace-linked record of each request

The point of the project is the observability, not the app. The app is kept
small on purpose so the instrumentation is the star of the demo.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid

from anthropic import AsyncAnthropic
from fastapi import FastAPI, HTTPException
from opentelemetry import trace
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

from config import Settings
from cost import estimate_cost_usd
from logging_setup import configure_logging, question_preview
from metrics import AppMetrics
from schemas import AskRequest, AskResponse, Scenario
from telemetry import build_otel_logging_handler, configure_telemetry

# Simulated latency (seconds) injected for the "slow" demo scenario. Clearly a
# demo device — it mimics a slow downstream dependency so the latency panels
# and the high-latency alert light up on demand. Not deceptive; not used in
# the "normal" path.
SLOW_SCENARIO_DELAY_SECONDS = 3.0

settings = Settings.load()

# --- Telemetry must be configured before the app is instrumented. ---
logger_provider = configure_telemetry(settings)
configure_logging(build_otel_logging_handler(logger_provider))

logger = logging.getLogger("glassbox")
tracer = trace.get_tracer("glassbox.ai_service")
app_metrics = AppMetrics()
anthropic_client = AsyncAnthropic(api_key=settings.anthropic_api_key)

app = FastAPI(
    title="Glassbox",
    description="A fully observable AI Q&A service (SigNoz + OpenTelemetry).",
    version="1.0.0",
)

# Auto-instrument FastAPI so every HTTP request gets a top-level server span.
# This is the one piece of auto-instrumentation we use — it is pure
# boilerplate, and the manual `claude_api_call` child span (below) carries all
# the domain-specific detail.
FastAPIInstrumentor.instrument_app(
    app, tracer_provider=trace.get_tracer_provider()
)


@app.get("/health")
async def health() -> dict[str, str]:
    """Liveness probe. Cheap, dependency-free, safe to hit from outside the VM."""
    return {"status": "ok", "service": settings.service_name}


@app.post("/ask", response_model=AskResponse)
async def ask(request: AskRequest) -> AskResponse:
    """Answer a question with Claude, fully instrumented end to end.

    The flow, and what each part contributes to observability:

    1. Start a timer and resolve a session_id (for cost attribution).
    2. Run the scenario-specific behavior inside a manual `claude_api_call`
       span, attaching rich attributes (model, tokens, cost, scenario).
    3. Record metrics (rate, latency, tokens, cost, errors, SLO).
    4. Emit one structured, trace-linked JSON log line.

    Steps 3 and 4 run for both success and failure via a `finally` block, so a
    failed request is just as observable as a successful one.
    """
    started = time.perf_counter()
    session_id = request.session_id or f"anon-{uuid.uuid4().hex[:8]}"
    scenario = request.scenario

    status = "ok"
    input_tokens = 0
    output_tokens = 0
    estimated_cost = 0.0
    answer = ""

    try:
        answer, input_tokens, output_tokens, estimated_cost = await _run_scenario(
            scenario=scenario,
            question=request.question,
            session_id=session_id,
        )
        return AskResponse(
            answer=answer,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_cost_usd=estimated_cost,
            latency_ms=_elapsed_ms(started),
        )
    except Exception:
        # Covers both the controlled "fail" scenario (an HTTPException) and any
        # unexpected error. We mark the status and re-raise so FastAPI returns
        # the right response, while the finally block still records the failed
        # request in metrics and logs — a failure is as observable as a success.
        status = "error"
        raise
    finally:
        latency_ms = _elapsed_ms(started)
        within_slo = status == "ok" and latency_ms <= settings.slo_latency_ms

        app_metrics.record_request(
            scenario=scenario.value,
            status=status,
            latency_ms=latency_ms,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_cost_usd=estimated_cost,
            session_id=session_id,
            within_slo=within_slo,
        )

        # One structured log line per request. Fields are flat scalars so they
        # become queryable attributes in SigNoz (and drive the log-based
        # alert); trace context is injected automatically so the log lines up
        # with its trace.
        logger.info(
            "ask_request_complete",
            extra={
                "scenario": scenario.value,
                "session_id": session_id,
                "question_preview": question_preview(request.question),
                "latency_ms": round(latency_ms, 2),
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "estimated_cost_usd": estimated_cost,
                "status": status,
            },
        )


async def _run_scenario(
    *, scenario: Scenario, question: str, session_id: str
) -> tuple[str, int, int, float]:
    """Execute the request body inside the manual `claude_api_call` span.

    Returns (answer, input_tokens, output_tokens, estimated_cost_usd).

    The span is where the observability story lives: on success it carries the
    model, token counts, and cost; on failure it records the exception and is
    flagged with `error=True` so it stands out in the SigNoz trace list.
    """
    with tracer.start_as_current_span("claude_api_call") as span:
        # Attributes known before the call — always useful for filtering.
        span.set_attribute("ai.model", settings.anthropic_model)
        span.set_attribute("ai.session_id", session_id)
        span.set_attribute("ai.scenario", scenario.value)
        span.set_attribute("ai.question_length", len(question))

        try:
            if scenario is Scenario.SLOW:
                # SIMULATED slowness: stand in for a sluggish downstream
                # dependency so latency panels/alerts can be demoed on demand.
                await asyncio.sleep(SLOW_SCENARIO_DELAY_SECONDS)

            if scenario is Scenario.FAIL:
                # SIMULATED failure: skip the API call entirely and raise a
                # controlled error so the trace/log/metric pipeline shows an
                # error end to end.
                raise HTTPException(
                    status_code=503,
                    detail="Simulated downstream failure (scenario=fail).",
                )

            answer, input_tokens, output_tokens = await _call_claude(question)
            estimated_cost = estimate_cost_usd(
                input_tokens,
                output_tokens,
                settings.input_cost_per_1k,
                settings.output_cost_per_1k,
            )

            # Attributes known after the call — the cost/usage story.
            span.set_attribute("ai.input_tokens", input_tokens)
            span.set_attribute("ai.output_tokens", output_tokens)
            span.set_attribute("ai.estimated_cost_usd", estimated_cost)

            return answer, input_tokens, output_tokens, estimated_cost
        except Exception as exc:
            # Record the exception on the span and flag it so failed requests
            # are trivially findable in SigNoz.
            span.record_exception(exc)
            span.set_attribute("error", True)
            raise


async def _call_claude(question: str) -> tuple[str, int, int]:
    """Call the Anthropic API and return (answer_text, input_tokens, output_tokens)."""
    message = await anthropic_client.messages.create(
        model=settings.anthropic_model,
        max_tokens=settings.max_tokens,
        messages=[{"role": "user", "content": question}],
    )
    # Claude returns content as a list of blocks; concatenate the text blocks.
    answer = "".join(
        block.text for block in message.content if block.type == "text"
    )
    return answer, message.usage.input_tokens, message.usage.output_tokens


def _elapsed_ms(started: float) -> float:
    """Milliseconds elapsed since a perf_counter start time."""
    return (time.perf_counter() - started) * 1000.0
