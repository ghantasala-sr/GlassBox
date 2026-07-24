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
  --tags=glassbox
```

- **`e2-medium`** (2 vCPU / 4 GB) comfortably runs the app + SigNoz for a demo.
  `e2-small` works if you keep traffic light.
- **30 GB disk** gives ClickHouse room to store telemetry.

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

## 5. Configure and deploy the app

```bash
# Clone the repo onto the VM.
git clone <your-repo-url> glassbox && cd glassbox

# Create the real environment file from the template and fill in secrets.
cp .env.example .env
nano .env          # set ANTHROPIC_API_KEY, confirm OTEL endpoint + network

# Build and start the app (joins the SigNoz network from docker-compose.yml).
docker compose up -d --build
```

`.env` is git-ignored and never leaves the VM. No secrets are ever committed.

---

## 6. Verify the service is live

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

## 7. Generate demo traffic (optional)

To populate the dashboards with a mix of healthy, slow, and failing requests
before a demo:

```bash
./scripts/demo_traffic.sh http://<VM-IP>:8000
```

See [scripts/demo_traffic.sh](../scripts/demo_traffic.sh).

---

## 8. Tear down

```bash
gcloud compute instances delete glassbox-vm --zone=us-central1-a
gcloud compute firewall-rules delete glassbox-api glassbox-signoz-ui
```
