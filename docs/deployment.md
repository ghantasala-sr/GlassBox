# Deploying Glassbox on GCP

Glassbox runs on a single small GCP Compute Engine VM: the app container and
the self-hosted SigNoz stack side by side. This keeps the demo cheap,
reproducible, and easy to reason about.

---

## 1. Create the VM

```bash
gcloud compute instances create glassbox-vm \
  --zone=us-central1-a \
  --machine-type=e2-medium \
  --image-family=debian-12 \
  --image-project=debian-cloud \
  --boot-disk-size=30GB \
  --tags=glassbox \
  --scopes=cloud-platform
```

- **`e2-medium`** (2 vCPU / 4 GB) comfortably runs the app + SigNoz for a demo.
  `e2-small` works if you keep traffic light.
- **30 GB disk** gives ClickHouse room to store telemetry.
- **`--scopes=cloud-platform`** lets the VM's service account call Vertex AI
  via Application Default Credentials — no API key needed (see step 5).

---

## 2. Firewall — expose only what's needed

Open only the ports required, scoped by the `glassbox` network tag.

```bash
# App API (health + ask)
gcloud compute firewall-rules create glassbox-api \
  --allow=tcp:8000 --target-tags=glassbox --source-ranges=0.0.0.0/0

# SigNoz UI
gcloud compute firewall-rules create glassbox-signoz-ui \
  --allow=tcp:3301 --target-tags=glassbox --source-ranges=0.0.0.0/0
```

> **Do not** open the OTLP ports (4317/4318) or ClickHouse to the internet —
> telemetry travels over the internal Docker network only. For a real
> deployment, restrict `--source-ranges` to your own IP instead of
> `0.0.0.0/0`.

---

## 3. Install Docker

```bash
gcloud compute ssh glassbox-vm --zone=us-central1-a

# On the VM:
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker "$USER"    # then log out/in so the group takes effect
```

---

## 4. Install SigNoz

Follow [signoz-setup.md](signoz-setup.md) to install the self-hosted SigNoz
stack (and MCP server) via Foundry. Confirm the `signoz-*` containers are `Up`
before deploying the app.

---

## 5. Enable Vertex AI access

Gemini is served through Vertex AI, so the project and the VM's service account
need access — this one-time GCP setup is what replaces managing an API key.

```bash
# 1. Enable the Vertex AI API on your project.
gcloud services enable aiplatform.googleapis.com

# 2. Grant the VM's service account permission to call Vertex.
#    (Use the VM's service account email — the project's default compute
#    service account unless you set a custom one at VM creation.)
gcloud projects add-iam-policy-binding "$GCP_PROJECT_ID" \
  --member="serviceAccount:<vm-service-account-email>" \
  --role="roles/aiplatform.user"
```

Gemini is a first-party Google model, so there is **no Model Garden terms
acceptance** to click — once the Vertex AI API is enabled and the service
account has `roles/aiplatform.user`, the model in `GEMINI_MODEL` is callable. If
a specific model returns 404, it isn't offered in your `GEMINI_LOCATION`; pick
another region (e.g. `us-central1`) or another model (e.g. `gemini-2.5-flash`).

---

## 6. Configure and deploy the app

```bash
# Clone the repo onto the VM.
git clone <your-repo-url> glassbox && cd glassbox

# Create the real environment file from the template.
cp .env.example .env
nano .env          # set GCP_PROJECT_ID + GEMINI_LOCATION, DEPLOY_ENV=production,
                   # confirm OTEL endpoint + network

# Build and start the app (joins the SigNoz network from docker-compose.yml).
docker compose up -d --build
```

`.env` is git-ignored and never leaves the VM. There is **no API key** — Vertex
auth is the VM's service account (ADC) — so `.env` holds only non-secret config.

> **One-shot:** [`scripts/deploy_gcp.sh`](../scripts/deploy_gcp.sh) automates the
> whole thing — VM, firewall, IAM (`roles/aiplatform.user`), Docker, and the
> `DEPLOY_ENV=production` container — in a single command.
>
> **Topology for the local-vs-production comparison:** both environments must
> report to **one** SigNoz. Point the VM's `OTEL_EXPORTER_OTLP_ENDPOINT` at a
> collector it can reach (SigNoz on the VM, or a publicly reachable SigNoz), and
> point your **local** app at that same collector with `DEPLOY_ENV=local`. Don't
> point the VM at a laptop's `localhost` — it can't reach it.

---

## 7. Verify the service is live

From **outside** the VM (replace `<VM-IP>` with the external IP):

```bash
curl http://<VM-IP>:8000/health
# -> {"status":"ok","service":"ai-service"}
```

Then send a real question and watch it appear in SigNoz:

```bash
curl -s http://<VM-IP>:8000/ask \
  -H 'content-type: application/json' \
  -d '{"question":"Explain observability in one sentence.","scenario":"normal"}'
```

Open `http://<VM-IP>:3301` → **Services** → `ai-service`.

---

## 8. Generate demo traffic (optional)

To populate the dashboards with a mix of healthy, slow, and failing requests
before a demo:

```bash
./scripts/demo_traffic.sh http://<VM-IP>:8000
```

See [scripts/demo_traffic.sh](../scripts/demo_traffic.sh).

---

## 9. Tear down

```bash
gcloud compute instances delete glassbox-vm --zone=us-central1-a
gcloud compute firewall-rules delete glassbox-api glassbox-signoz-ui
```
