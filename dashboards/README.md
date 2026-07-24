# Glassbox Dashboard

One dashboard, eight panels, one connected story: **is the AI service healthy,
fast, affordable — and if not, exactly where does it hurt?**

- **[`glassbox-dashboard.json`](glassbox-dashboard.json)** — importable SigNoz
  export (**Dashboards → + New dashboard → Import JSON**).
- **This file** — the human-readable source of truth. SigNoz occasionally
  shifts its import schema between versions; if a panel imports blank, rebuild
  it in the Query Builder from the exact spec below. Every metric name matches
  [`ai-service/metrics.py`](../ai-service/metrics.py).

All panels label by **`scenario`** wherever relevant, so `normal` / `slow` /
`fail` traffic can be compared side by side — that contrast is the whole demo.

---

## Panels

### 1. Request rate (req/s) by scenario — *metric*
- **Metric:** `ai_requests_total` · time-agg **rate** · space-agg **sum** ·
  group by **`scenario`**.
- **Reads:** baseline throughput. Healthy = steady/expected line. A cliff to
  zero = the service stopped receiving or handling traffic.

### 2. Latency p50 / p95 / p99 (ms) by scenario — *metric (from histogram)*
- **Metric:** `ai_request_latency_ms.bucket` · three queries at **p50 / p95 /
  p99** · group by **`scenario`**. (SigNoz splits an OTel histogram into
  `.bucket` / `.count` / `.sum` — percentiles are computed from `.bucket`, so
  query that name, not the bare `ai_request_latency_ms`.)
- **Reads:** tail latency, which is what users actually feel. Healthy = p95
  well under the 2000ms SLO for `normal`. The `slow` scenario spikes p95/p99
  by design, so this panel visibly separates a slow *dependency* from a slow
  *service*.

### 3. Error rate (%) — *metric (formula)*
- **Formula:** `ai_request_errors_total / ai_requests_total * 100`.
- **Reads:** a *percentage*, so the 5% alert threshold means the same at 10
  req/s or 1000 req/s. Healthy = flat at ~0%. The `fail` scenario lifts it.

### 4. Token usage (tokens/s): input vs output — *metric*
- **Metrics:** `ai_input_tokens_total` and `ai_output_tokens_total` · rate.
- **Reads:** the cost *driver*. Output tokens are ~5x the price of input, so a
  rising output line explains a rising bill before the money panel does.

### 5. Estimated spend (cumulative USD) — *metric*
- **Metric:** `ai_estimated_cost_usd_total` · increase.
- **Reads:** money over time. The line only climbs; its **slope is the burn
  rate**. A sudden steepening = something got expensive — cross-check panels 4
  and 6.

### 6. Top sessions by estimated cost (USD) — *metric (table)*
- **Metric:** `ai_cost_per_session_usd` · increase · group by **`session_id`**
  · table, sorted descending.
- **Reads:** turns "the app is expensive" into "**this** session is expensive."
  The actionable per-user/per-tenant cost view.

### 7. % requests under 2000ms SLO — *metric (formula)*
- **Formula:** `ai_requests_under_slo_total / ai_requests_total * 100`.
- **Reads:** SLO attainment / error-budget burn. Healthy = pinned near/above
  the target (e.g. 99%). Every dip is budget spent — sustained dips mean the
  budget is burning and the latency alert is about to fire.

### 8. Recent error logs (cross-signal entry point) — *log*
- **Source:** structured logs filtered to `status = "error"`, showing
  `trace_id`, `session_id`, `scenario`.
- **Reads:** the start of the **trace ↔ log ↔ metric** loop (see below).

### 9–11. Local vs Production: Same Code, Different Reality — *metric (the centerpiece)*
All three split the **same code** by `deployment.environment` (set from
`DEPLOY_ENV` = `local` / `production`), grouping by that label:
- **9. p95 latency by environment** — local is tight; production shows real
  variance (network hops, cold starts, provider jitter).
- **10. error rate (%) by environment** — formula `A/B*100` with both counters
  grouped by environment. Local failures are mostly the simulated `fail`
  scenario; production also shows transient failures organically.
- **11. estimated spend by environment** — confirms cost is consistent for the
  same code, or exposes prod retries/latency inflating it.

> **Why this matters:** without observability, the gap between "works on my
> machine" and "works in production" is invisible until a user complains. These
> panels make that gap measurable and visible for identical code — filterable
> in the same SigNoz instance because every signal carries
> `deployment.environment`.

---

## The cross-signal workflow (panel 7 → 8 → trace → panels)

The point of instrumenting all three pillars is that they connect:

1. **Metric** — panel 7 dips, or panel 3 spikes: *something is wrong.*
2. **Log** — panel 8 shows the matching error log line with its `trace_id`.
3. **Trace** — click that `trace_id` → open the exact trace → see the
   `gemini_api_call` span flagged `error=true` (or a 3s `slow` span).
4. **Back to metrics** — that same moment is the spike you saw in panels 2/3.

One incident, followed cleanly across all three signals — no guessing.

---

## Query Builder queries (the 3 required, documented)

Each is expressed in SigNoz's Query Builder. The note on each explains why it's
awkward in plain PromQL/LogQL — the track's "Query Builder vs PromQL/LogQL"
framing.

### Query 1 — p95 latency grouped by scenario
- **Data:** metric `ai_request_latency_ms.bucket` · aggregation **p95** ·
  **group by `scenario`**.
- **Surfaces:** which *kind* of traffic is slow, not just that latency is high.
- **Why Query Builder:** percentiles over an OTel histogram in PromQL mean
  hand-writing `histogram_quantile(0.95, sum(rate(..._bucket[5m])) by (le,
  scenario))` and getting the `le`/`by` grouping exactly right. The Query
  Builder makes "p95, grouped by scenario" two dropdowns.

### Query 2 — top 5 sessions by cumulative estimated cost
- **Data:** metric `ai_cost_per_session_usd` · aggregation **sum/increase** ·
  **group by `session_id`** · order **desc** · **limit 5** · table panel.
- **Surfaces:** the most expensive sessions/users — cost attribution, not just
  a global total.
- **Why Query Builder:** "top-N by a grouped aggregate, sorted, limited, as a
  table" is a `topk(5, sum by (session_id) (...))` incantation in PromQL and
  still doesn't render as a clean ranked table. Here it's group-by +
  order-by + limit.

### Query 3 — error-rate trend, grouped by hour
- **Data:** formula `A/B*100` where A = `ai_request_errors_total`,
  B = `ai_requests_total`, over a rolling window, **bucketed hourly**.
- **Surfaces:** whether failures are a blip or a worsening trend across the day.
- **Why Query Builder:** a ratio of two counters *and* a time bucket means
  composing two `rate()` queries into a division with aligned windows in
  PromQL. The Query Builder expresses "A/B*100" as a first-class formula across
  two named queries.

---

## Importing

1. SigNoz UI → **Dashboards** → **+ New dashboard** → **Import JSON**.
2. Upload `glassbox-dashboard.json`.
3. Generate data first (`scripts/demo_traffic.sh`) so panels aren't empty.
4. If a panel is blank after import, rebuild it from its spec above — the
   metric names and aggregations are exact.
