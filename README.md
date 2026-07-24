# Glassbox — A Fully Observable AI Q&A Service

> **"Your AI Agents Are a Black Box."** Glassbox is the direct answer: a simple
> AI service where **every single request is fully explainable** — how slow it
> was, how much it cost, and exactly why it failed — using OpenTelemetry and a
> self-hosted **SigNoz**.

Glassbox is a small FastAPI service that answers questions with Gemini (Google's
LLM, on Vertex AI). That's
the whole app — on purpose. The point isn't the app; it's that the app is
instrumented so deeply that observability stops being abstract. A judge can
send one request and watch it flow through **traces, metrics, and logs**, land
on a dashboard, and — when it goes wrong — trip an alert. *This is what "not a
black box" looks like.*

---

## Table of contents

1. [Why observability for AI](#1-why-observability-for-ai)
2. [Built during the hackathon window](#2-built-during-the-hackathon-window)
3. [Architecture](#3-architecture)
4. [Running it (local + GCP)](#4-running-it)
5. [Demo walkthrough](#5-demo-walkthrough)
6. [Screenshots / recording](#6-screenshots--recording)
7. [Judging-criteria alignment](#7-judging-criteria-alignment)
8. [Signals & Dashboards Explained](#8-signals--dashboards-explained) ← *the main read*

---

## 1. Why observability for AI

A production AI service has three failure modes that are invisible without
instrumentation:

- **It's slow** — but is it *your* code, or a slow model/dependency?
- **It's expensive** — but *which* users or requests are burning the budget?
- **It's failing** — but *where*, and is one user stuck in a loop?

From the outside, all three look identical: "the app feels off." Glassbox makes
each one a specific, clickable answer. Every `/ask` request emits:

- a **trace** — the request broken into timed spans, with model, token, and
  cost attributes on the `gemini_api_call` span;
- **metrics** — rate, latency percentiles, token counts, estimated cost,
  errors, cost-per-session, and SLO attainment;
- a **structured JSON log** — carrying the request's `trace_id`, so a trace and
  its log line are one click apart.

---

## 2. Built during the hackathon window

**Everything in this repository was designed and written during the "Agents of
SigNoz" hackathon window (July 20–26, 2026).** This is a clean, fresh build:

- No code, files, or logic were reused from any project built before this date.
- The author did prior, unrelated personal learning with OpenTelemetry before
  the hackathon; **none of that code was copied, ported, or referenced here.**
  Glassbox shares nothing with it beyond the common OpenTelemetry/FastAPI
  concepts any such project would use.
- SigNoz is **self-hosted via Foundry** (not SigNoz Cloud), per hackathon rules,
  with committed [`casting.yaml`](casting.yaml) /
  [`casting.yaml.lock`](casting.yaml.lock) for reproducible deployment.

Track: **02 — Signals & Dashboards.** The project prioritizes *depth* of SigNoz
usage (traces + metrics + logs + a story-driven dashboard + Query Builder +
alerts across all three pillars) over breadth of features.

---

## 3. Architecture

One service, one VM, all three signals into one SigNoz.

```
                          ┌──────────────────────────────────────────┐
                          │              GCP VM (e2-medium)            │
                          │                                            │
  client                  │   ┌─────────────────────┐                  │
  curl / demo   ── POST ──┼──▶│  Glassbox ai-service │                  │
  /ask          ── /health│   │  (FastAPI, Python)   │                  │
                          │   │                      │                  │
                          │   │  POST /ask           │──┐ Vertex AI (ADC)│
                          │   │   ├─ FastAPI span     │  └───────────────┼──▶ Gemini
                          │   │   └─ gemini_api_call  │                  │
                          │   └─────────┬────────────┘                  │
                          │             │ OTLP/gRPC :4317                │
                          │             │ (traces + metrics + logs)      │
                          │             ▼                                │
                          │   ┌──────────────────────────────────────┐  │
                          │   │      SigNoz (self-hosted, Foundry)     │ │
                          │   │  otel-collector → clickhouse           │  │
                          │   │  query-service → frontend :3301        │  │
                          │   │  alertmanager · (MCP server, stretch)  │  │
                          │   └──────────────────────────────────────┘  │
                          └──────────────────────────────────────────────┘

           Signals:  trace  ─┐
                     metric ─┼─▶ one dashboard, one story, alerts on all three
                     log    ─┘
```

Code map:

| Path | Role |
| ---- | ---- |
| [`ai-service/main.py`](ai-service/main.py) | FastAPI app; `/ask` + `/health` + `/` (UI); the instrumented request flow |
| [`ai-service/static/index.html`](ai-service/static/index.html) | Browser console served at `/` — ask questions, Local-vs-Production compare |
| [`ai-service/telemetry.py`](ai-service/telemetry.py) | OTel providers + OTLP exporters for traces/metrics/logs |
| [`ai-service/metrics.py`](ai-service/metrics.py) | Every custom metric instrument, in one place |
| [`ai-service/logging_setup.py`](ai-service/logging_setup.py) | Structured JSON logs with trace-context injection |
| [`ai-service/cost.py`](ai-service/cost.py) | Token → USD cost estimate (configurable rates) |
| [`ai-service/config.py`](ai-service/config.py) · [`schemas.py`](ai-service/schemas.py) | Env config · API request/response models |
| [`dashboards/`](dashboards/) | Dashboard JSON export + panel-by-panel docs |
| [`alerts/README.md`](alerts/README.md) | 3 alert configs (2 metric + 1 log-based) |
| [`docs/`](docs/) | SigNoz setup, GCP deployment, MCP (stretch) |

---

## 4. Running it

### Locally (Docker Compose)

```bash
# 1. Stand up self-hosted SigNoz via Foundry (creates the shared network).
#    See docs/signoz-setup.md.
foundry install

# 2. Configure (no API key — Vertex uses GCP Application Default Credentials).
cp .env.example .env
#    edit .env: set GCP_PROJECT_ID + GCP_REGION (everything else has defaults)
#    locally, authenticate once: gcloud auth application-default login

# 3. Build + run the app, joined to the SigNoz network.
docker compose up -d --build

# 4. Verify.
curl localhost:8000/health          # {"status":"ok","service":"ai-service"}
./scripts/demo_traffic.sh           # populate the dashboard
```

Open the SigNoz UI at `http://localhost:3301` → **Services → `ai-service`**.

The app also serves a **browser console** at `/` — open `http://localhost:8000/`
(or your mapped port / the production VM's IP) to ask questions, switch scenarios,
and run a live **Local vs Production** comparison of the exact same code.

### In production (GCP)

A single small Compute Engine VM runs the app container and SigNoz together.
Full steps — VM creation, minimal firewall rules, Docker install, one-time
Vertex AI enablement (API + IAM, no key), `.env`, liveness check — are in
**[docs/deployment.md](docs/deployment.md)**.

---

## 5. Demo walkthrough

The three scenarios let you *manufacture* healthy, slow, and failing traffic on
demand and watch each look different in SigNoz. (The slow delay and the failure
are clearly labeled simulations in [`main.py`](ai-service/main.py) — nothing
deceptive.) Every request is also tagged with `deployment.environment`
(`DEPLOY_ENV` = `local` / `production`), so you run this same walkthrough in
**both** environments and compare them — the centerpiece (Step 5).

> **The core argument:** *Without observability, the gap between "works on my
> machine" and "works in production" is invisible until a user complains. With
> Glassbox's instrumentation, that gap is measurable, visible, and explainable —
> you can literally see, in the same dashboard, how production conditions differ
> from local conditions, for the exact same code.*

### Step 1 — a normal request (the happy path)

```bash
curl -s localhost:8000/ask -H 'content-type: application/json' \
  -d '{"question":"What is observability?","session_id":"alice","scenario":"normal"}'
```

Response includes `answer`, `input_tokens`, `output_tokens`,
`estimated_cost_usd`, `latency_ms`.

**In SigNoz:** a trace with a `POST /ask` span and a `gemini_api_call` child
span (carrying `ai.model`, `ai.input_tokens`, `ai.estimated_cost_usd`, …). The
request rate panel ticks up; latency sits well under the 2000ms SLO; the
matching JSON log line shows `"status":"ok"` with the same `trace_id`.

### Step 2 — a slow request (a slow dependency)

```bash
curl -s localhost:8000/ask -H 'content-type: application/json' \
  -d '{"question":"Why so slow?","session_id":"bob","scenario":"slow"}'
```

**In SigNoz:** the trace's `gemini_api_call` span visibly spans ~3s. The
**latency p95/p99 panel** jumps for `scenario=slow` while `normal` stays flat —
you can *see* the slowness is isolated to that traffic. The **SLO panel** dips.
Sustain it and the **high-p95-latency alert** fires.

### Step 3 — a failed request (an outage)

```bash
curl -s -i localhost:8000/ask -H 'content-type: application/json' \
  -d '{"question":"break it","session_id":"carol","scenario":"fail"}'
```

Returns HTTP 503.

**In SigNoz:** the trace is flagged with `error=true` and carries the recorded
exception. The **error-rate panel** rises; the error appears in the **error-log
panel** with `carol`'s `session_id`. Repeat it 3× for `carol` and the
**log-based "stuck user" alert** fires — something the aggregate error metric
alone would miss.

### Step 4 — follow one incident across all three signals

From the error-log panel, click a failed request's `trace_id` → land on the
exact trace → see the flagged span → note the timestamp → find that same moment
as the spike in the metric panels. **One incident, three signals, zero
guessing.** This cross-signal loop is the core of the per-request story.

### Step 5 — Local vs Production: the same code, two realities *(centerpiece)*

Run the exact same image in two places, distinguished only by `DEPLOY_ENV`:

- **Local** — your machine, `DEPLOY_ENV=local`: controlled, predictable, no real
  network variance, no concurrent users.
- **Production** — the GCP VM, `DEPLOY_ENV=production`: publicly reachable and
  subject to real network latency, cold starts, and provider jitter.

Send the same normal/slow/fail traffic to each. **In SigNoz**, the **"Local vs
Production" panel group** splits every series by `deployment.environment`:

- **p95 latency** — local sits tight; production fans out. The gap is right
  there on one chart, for identical code.
- **error rate** — locally, failures are the *simulated* `fail` scenario; in
  production, transient failures also appear **organically**.
- **cost** — confirms spend is consistent, or exposes prod retries inflating it.

**Simulated vs organic (state this when presenting):** `slow` and `fail` are
deliberate simulations (labeled in [`main.py`](ai-service/main.py)). Any latency
spread or transient error in the `production` series that appears *without*
those scenarios is real-world behavior observed in production.

---

## 6. Screenshots / recording

> **TODO before final submission:** add dashboard screenshots (normal vs slow
> vs fail) and a 2–3 minute recorded walkthrough link here.
>
> - `docs/img/dashboard-overview.png`
> - `docs/img/trace-gemini-api-call.png`
> - `docs/img/alert-fired.png`
> - Demo video: _<link>_

---

## 7. Judging-criteria alignment

| Criterion | How Glassbox addresses it |
| --------- | ------------------------- |
| **Potential Impact** | Every production AI app faces the slow/expensive/failing-and-blind problem. Glassbox is a drop-in pattern — trace the model call, attach cost, correlate logs — that any team can copy. The environment-tagged **local-vs-production** comparison turns the invisible "works on my machine" gap into a measurable, on-screen delta for identical code. Cost-per-session maps directly to real money. |
| **Technical Excellence** | Explicit OTel SDK setup (no hidden "magic"), all three pillars, a cost model, an SLO/error-budget metric, trace↔log correlation, keyless Gemini-on-Vertex auth (GCP ADC — no API key in production), clean typed modular Python, pinned deps, non-root Docker image. |
| **Best Use of SigNoz** | Traces + metrics + logs, a story-driven dashboard, 3 non-trivial Query Builder queries (with a note on why each beats raw PromQL/LogQL), and alerts spanning **all three** pillars — including a genuinely log-based alert. See §8. |
| **User Experience** | One endpoint, one `docker compose up`, one dashboard that reads top-to-bottom as a story. Scenarios make the value demonstrable in 60 seconds. |
| **Presentation Quality** | This README + the [Signals & Dashboards Explained](#8-signals--dashboards-explained) walkthrough are written so someone with zero context understands *what* was built and *why every signal decision was made.* |

---

## 8. Signals & Dashboards Explained

*This is the section to read to evaluate "Best Use of SigNoz." It walks through
every signal and every dashboard panel in plain language: what it measures,
why it was chosen, which pillar it comes from, and what healthy vs unhealthy
looks like.*

### The three pillars, and why each exists here

| Pillar | In Glassbox | Answers |
| ------ | ----------- | ------- |
| **Traces** | FastAPI request span + a manual `gemini_api_call` child span with `ai.*` attributes | *For this one request, where did the time go and why did it fail?* |
| **Metrics** | 8 custom instruments in [`metrics.py`](ai-service/metrics.py), labeled by `scenario`/`session_id`/`deployment.environment` | *Across all requests, what are the rate/latency/cost/error/SLO trends?* |
| **Logs** | One structured JSON line per request, carrying `trace_id` | *Give me the exact, queryable record — and a bridge back to the trace.* |

They're designed to interlock: a metric tells you *something* is wrong, a log
gives you the specific record, and its `trace_id` opens the trace that shows
*why*. And every one of the three carries `deployment.environment` (from
`DEPLOY_ENV`), so the same pillars can be filtered and compared across local and
production in one instance — see *Local vs Production* below.

### Traces — what each span carries and why

- **`POST /ask` span** (auto, FastAPI) — the request envelope: HTTP status,
  duration, route. This is boilerplate, so it's the one thing auto-instrumented.
- **`gemini_api_call` span** (manual, in [`main.py`](ai-service/main.py)) — the
  part that matters, so it's built by hand. Attributes: `ai.model`,
  `ai.session_id`, `ai.scenario`, `ai.question_length`, `ai.input_tokens`,
  `ai.output_tokens`, `ai.estimated_cost_usd`. On failure it calls
  `span.record_exception()` and sets `error=true`.
- **Healthy vs unhealthy:** healthy = a short `gemini_api_call` with token/cost
  attributes present. Unhealthy = a ~3s span (`slow`) or a red `error=true` span
  with a recorded exception (`fail`).

### Metrics — every instrument, and why it was chosen

| Metric | Type | Why it exists | Healthy reading |
| ------ | ---- | ------------- | --------------- |
| `ai_requests_total` | counter (by `scenario`, `status`) | throughput + the denominator for error/SLO ratios | steady, expected line |
| `ai_request_latency_ms` | histogram (by `scenario`) | percentiles are what users feel; average hides the tail | p95 well under SLO |
| `ai_input_tokens_total` / `ai_output_tokens_total` | counters | split cost *drivers* — output is ~5× input | proportional to traffic |
| `ai_estimated_cost_usd_total` | counter | make spend visible as it accrues | slope matches expectation |
| `ai_request_errors_total` | counter (by `scenario`) | numerator for error rate + alert | flat near zero |
| `ai_cost_per_session_usd` | counter (by `session_id`) | **cost attribution** — turns a global bill into per-user cost; a deliberate design choice, not a default | no single session dominating |
| `ai_requests_under_slo_total` | counter | SLO numerator, paired with `ai_requests_total` | tracks total closely |

The consistent **`scenario`** label is what lets the dashboard compare
`normal` / `slow` / `fail` side by side — without it, a slow-dependency problem
and a broken-service problem would blur together.

### Logs — why structured, and the privacy rule

Each request logs one JSON object with `trace_id`, `span_id`, `scenario`,
`question_preview`, `latency_ms`, `input_tokens`, `output_tokens`,
`estimated_cost_usd`, `status`. JSON (not free text) means **every field is
queryable and alertable**. The `trace_id` is what makes the click-to-trace
correlation work. **Privacy:** only the first ~80 characters of the question
are ever logged (`question_preview`) — never the full user content, never
secrets. Healthy = `"status":"ok"`; unhealthy = repeated `"status":"error"` for
one `session_id` (a stuck user).

### Dashboard panels — the one-screen story

Full per-panel spec: **[dashboards/README.md](dashboards/README.md)**. In short,
top to bottom: **(1)** request rate → **(2)** latency p50/p95/p99 → **(3)**
error rate % → **(4)** input vs output tokens → **(5)** cumulative spend →
**(6)** top sessions by cost → **(7)** % under SLO → **(8)** recent error logs
(the cross-signal entry point) → **(9–11)** the **Local vs Production** group
(latency / error rate / cost, split by `deployment.environment`). It reads as:
*how much traffic, how fast, how many errors, what's it costing, who's costing
it, are we meeting our objective, where to start digging, and how does the same
code behave in production vs local.*

### Local vs Production — the same code, different reality

`deployment.environment` (from `DEPLOY_ENV`) tags every trace, metric, and log,
so the identical Glassbox image reports as `local` from your machine and
`production` from the GCP VM into one SigNoz. Panels 9–11 group latency, error
rate, and cost by that label.

- **Healthy:** the local and production tracks sit close together.
- **What the gap means:** production p95 well above local = real network,
  cold-start, and provider variance that "works on my machine" hid. That gap,
  for *identical code*, is exactly what observability surfaces before a user
  ever complains — the project's core argument, made literal on one chart.

### The 3 Query Builder queries (and why they beat raw PromQL/LogQL)

1. **p95 latency grouped by `scenario`** — *which kind of traffic is slow.* In
   PromQL this is a hand-built `histogram_quantile(0.95, sum(rate(..._bucket))
   by (le, scenario))`; the Query Builder makes it two dropdowns.
2. **Top-5 sessions by cumulative cost** — *who is expensive.* PromQL's
   `topk(5, sum by (session_id)(...))` doesn't render as a clean ranked table;
   the Query Builder does group-by + order-by + limit into a table natively.
3. **Error-rate trend bucketed hourly** — *blip or worsening.* A ratio of two
   counters over aligned time windows is a fiddly composition in PromQL; the
   Query Builder expresses it as a first-class `A/B*100` formula.

*(Full queries and rationale: [dashboards/README.md](dashboards/README.md#query-builder-queries-the-3-required-documented).)*

### The 3 alerts (condition + why that threshold)

1. **High p95 latency > 2000ms for 5m** (*metric*) — 2000ms is the SLO; p95 (not
   average) because the tail is what hurts.
2. **Error rate > 5% over 5m** (*metric*, formula) — a volume-independent
   "clearly broken, not noise" line.
3. **≥3 `status:error` logs for one `session_id` in 5m** (*log-based*) — catches
   a **stuck user**, which the aggregate error rate hides (five users failing
   once ≠ one user failing five times). Built from the log pipeline specifically,
   to demonstrate log-based alerting.

*(Full configs: [alerts/README.md](alerts/README.md).)*

---

**In one line:** Glassbox takes a deliberately tiny AI app and makes it
*completely transparent* — so "the AI is a black box" becomes "click the trace."
