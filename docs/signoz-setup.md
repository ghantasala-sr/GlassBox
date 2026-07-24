# Self-Hosting SigNoz via Foundry

Glassbox sends all telemetry to a **self-hosted** SigNoz instance (SigNoz
Cloud is not used — per hackathon rules). This guide covers installing SigNoz
and its MCP server via **Foundry** on the deployment VM, pointing the app at
the local OTLP receiver, and the reproducibility files judges need.

> Everything here is **setup documentation**, not application code. The app
> itself is agnostic to how SigNoz is installed — it only needs an OTLP
> endpoint.

---

## 1. Prerequisites

- A Linux VM (see [deployment.md](deployment.md) for the GCP steps).
- Docker + Docker Compose installed.
- [Foundry](https://foundry.wemakedevs.org) CLI installed and authenticated.
  Foundry is the hackathon-sanctioned installer that provisions SigNoz and its
  MCP server as a managed bundle.

---

## 2. Install SigNoz with Foundry

Foundry describes what to install in a **`casting.yaml`** manifest and pins
exact versions in **`casting.yaml.lock`**. Both files are committed at the repo
root so judges can reproduce the *identical* deployment.

```bash
# From the repo root, where casting.yaml lives.
foundry install
```

This brings up the full self-hosted SigNoz stack:

| Component                | Role                                              |
| ------------------------ | ------------------------------------------------- |
| `signoz-otel-collector`  | Receives OTLP telemetry (gRPC :4317, HTTP :4318)  |
| `signoz-query-service`   | Query API behind the UI, Query Builder, alerting  |
| `signoz-frontend`        | The SigNoz web UI (default :3301)                 |
| `signoz-clickhouse`      | Columnar store for traces / metrics / logs        |
| `signoz-alertmanager`    | Delivers alert notifications                      |

Confirm everything is healthy:

```bash
docker ps            # all signoz-* containers should be "Up"
docker network ls    # note the network name (used below)
```

---

## 3. Point Glassbox at the local OTLP receiver

The app reads its exporter endpoint from `OTEL_EXPORTER_OTLP_ENDPOINT`. Because
the app container and the SigNoz collector share a Docker network, the app
addresses the collector **by container name**, not `localhost`:

```dotenv
# .env
OTEL_EXPORTER_OTLP_ENDPOINT=http://signoz-otel-collector:4317
OTEL_SERVICE_NAME=ai-service
```

Then attach the app to SigNoz's network. `docker-compose.yml` declares the
network as **external** so it joins the Foundry-managed one instead of creating
a rival network:

```yaml
networks:
  signoz-net:
    external: true
    name: signoz-net   # <- match the name from `docker network ls`
```

If your install's network is named differently (e.g. `signoz_default`), update
the `name:` field to match.

> **Local-only alternative:** running the app outside Docker for quick iteration?
> Point it at the collector's published port on the host instead:
> `OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4317`.

---

## 4. Verify telemetry is flowing

1. Start the app: `docker compose up -d --build`.
2. Send a request:
   ```bash
   curl -s localhost:8000/ask -H 'content-type: application/json' \
     -d '{"question":"What is observability?","scenario":"normal"}'
   ```
3. Open the SigNoz UI (`http://<VM-IP>:3301`).
   - **Services** → you should see **`ai-service`**.
   - **Traces** → a trace with a `POST /ask` server span and a
     `claude_api_call` child span carrying `ai.*` attributes.
   - **Logs** → a JSON log line with a matching `trace_id`.
   - **Metrics** → `ai_requests_total`, `ai_request_latency_ms`, etc.

If the service does not appear, check `docker logs signoz-otel-collector` and
confirm the app and collector are on the same network.

---

## 5. Reproducibility files (required for judges)

Committed at the repo root:

- **`casting.yaml`** — the Foundry manifest declaring the SigNoz + MCP bundle.
- **`casting.yaml.lock`** — pinned versions for a byte-for-byte reproducible
  install.

Do **not** delete these — they are what let a judge run `foundry install` and
stand up the same observability backend Glassbox was demoed against.

---

## 6. Next steps

- Import the dashboard: [`dashboards/`](../dashboards/) → SigNoz UI →
  **Dashboards** → **Import JSON**.
- Configure alerts: see [`alerts/README.md`](../alerts/README.md).
- (Optional) Enable the SigNoz MCP server: see [`mcp/README.md`](mcp/README.md).
