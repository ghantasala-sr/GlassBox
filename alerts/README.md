# Glassbox Alerts

Three alerts, deliberately spanning **all three telemetry pillars** so alerting
isn't just bolted onto metrics — each pillar can page you:

| # | Alert                         | Signal source | SigNoz alert type |
| - | ----------------------------- | ------------- | ----------------- |
| 1 | High p95 latency              | **Metric**    | Metric-based      |
| 2 | Error rate too high           | **Metric**    | Metric-based      |
| 3 | Repeated failures per session | **Log**       | Log-based         |

Create each in the SigNoz UI: **Alerts → New Alert**, pick the alert type, then
enter the Query Builder condition below. Thresholds are chosen to match the SLO
in [`.env.example`](../.env.example) (`SLO_LATENCY_MS=2000`).

---

## Alert 1 — High p95 latency (metric)

- **Type:** Metric-based alert.
- **Condition:** `ai_request_latency_ms`, aggregation **p95**, grouped by
  `scenario`.
- **Trigger:** p95 **> 2000ms** for **5 minutes**.
- **Why this threshold:** 2000ms is the service's SLO. p95 (not average) is
  used because averages hide the tail — a few very slow requests are exactly
  what upsets users, and averaging them away defeats the purpose.
- **What it catches:** a genuinely slow service or a slow downstream
  dependency (the `slow` scenario reproduces this on demand).

```
metric:      ai_request_latency_ms
aggregation: p95
group by:    scenario
condition:   above 2000 for 5m
severity:    warning
```

---

## Alert 2 — Error rate too high (metric)

- **Type:** Metric-based alert (formula).
- **Condition:** `ai_request_errors_total / ai_requests_total * 100`.
- **Trigger:** error rate **> 5%** over a **5-minute** rolling window.
- **Why this threshold:** 5% is a common "something is clearly wrong, not just
  noise" line for a low-volume service. Expressing it as a *percentage* (a
  formula over two counters) keeps the threshold meaningful whether traffic is
  1 req/s or 100 req/s.
- **What it catches:** a spike in failed requests (the `fail` scenario
  reproduces this).

```
query A:     ai_request_errors_total   (rate, sum)
query B:     ai_requests_total          (rate, sum)
formula:     A/B*100
condition:   above 5 for 5m
severity:    critical
```

---

## Alert 3 — Repeated failures for one session (log-based)

- **Type:** **Log-based** alert — built from the structured JSON log pipeline,
  *not* derived from metrics or traces. This is what demonstrates log-based
  alerting depth.
- **Condition:** count of log lines where `status = "error"`, **grouped by
  `session_id`**.
- **Trigger:** **≥ 3** error logs for the **same `session_id`** within **5
  minutes**.
- **Why this threshold:** a single failure is often transient and
  self-resolves; three failures in five minutes for one session means a user
  is **stuck in a failure loop** — a UX emergency the aggregate error-rate
  metric can hide (5 users failing once looks the same as one user failing five
  times, but only the latter is a stuck user). Grouping by `session_id` is what
  separates them.
- **Why it must be log-based:** the per-session failure pattern lives in the
  structured log fields (`session_id` + `status`). It is a property of
  *individual log records grouped by a high-cardinality key*, which is a
  natural fit for a log query and an awkward one for a metric.

```
source:      logs
filter:      status = "error"
group by:    session_id
condition:   count >= 3 in 5m  (per session_id)
severity:    critical
```

---

## Notifying

Point all three at a notification channel in **Settings → Alert Channels**
(Slack / email / webhook). For the demo, a Slack webhook makes the
`fail`-scenario alert visible live.

## Reproducing during a demo

```bash
# Fire alerts 2 and 3: several failures for one session.
for i in $(seq 1 4); do
  curl -s localhost:8000/ask -H 'content-type: application/json' \
    -d '{"question":"boom","session_id":"stuck-user","scenario":"fail"}' >/dev/null
done

# Fire alert 1: sustained slow requests.
for i in $(seq 1 6); do
  curl -s localhost:8000/ask -H 'content-type: application/json' \
    -d '{"question":"why so slow","scenario":"slow"}' >/dev/null
done
```
