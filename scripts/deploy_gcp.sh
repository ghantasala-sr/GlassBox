#!/usr/bin/env bash
#
# One-shot PRODUCTION deploy of Glassbox to a GCP Compute Engine VM.
#
# Deploys the SAME image as local, tagged DEPLOY_ENV=production, so its signals
# land next to your local ones in the same SigNoz instance — that's what makes
# the "Local vs Production" dashboard group show two tracks.
#
# On the VM, Vertex authenticates via the VM's service account (ADC through the
# metadata server) — no key file, no ADC mount needed (unlike local).
#
# Prereqs:
#   - gcloud authenticated (`gcloud auth login`)
#   - the repo pushed to a git remote the VM can clone (REPO_URL below)
#
# ── The comparison lives in ONE SigNoz. ────────────────────────────────────
# Both environments must report to the same collector. Set OTLP_ENDPOINT to a
# collector the VM can actually reach:
#   - SigNoz on THIS VM     -> run SigNoz here too, join its network, use its
#                              collector service name (e.g. signoz-otel-collector:4317)
#   - SigNoz reachable pub.  -> http://<signoz-host>:4317  (firewall it to your IPs)
# Do NOT point the VM at a laptop's localhost — the VM cannot reach that.
# Then point your LOCAL app's OTEL_EXPORTER_OTLP_ENDPOINT at the same collector
# with DEPLOY_ENV=local, and the two tracks converge in one dashboard.
# ────────────────────────────────────────────────────────────────────────────

set -euo pipefail

PROJECT="${PROJECT:-aide-project-1783548924}"
ZONE="${ZONE:-us-central1-a}"
VM_NAME="${VM_NAME:-glassbox-prod}"
MACHINE_TYPE="${MACHINE_TYPE:-e2-medium}"
REPO_URL="${REPO_URL:-https://github.com/ghantasala-sr/GlassBox.git}"
GEMINI_LOCATION="${GEMINI_LOCATION:-us-central1}"
GEMINI_MODEL="${GEMINI_MODEL:-gemini-2.5-flash}"
# REQUIRED: where production telemetry is sent (see topology note above).
OTLP_ENDPOINT="${OTLP_ENDPOINT:?set OTLP_ENDPOINT to a collector the VM can reach}"

echo "==> Creating VM ${VM_NAME} (${MACHINE_TYPE}) in ${ZONE} / ${PROJECT}"
gcloud compute instances create "$VM_NAME" \
  --project="$PROJECT" --zone="$ZONE" --machine-type="$MACHINE_TYPE" \
  --image-family=debian-12 --image-project=debian-cloud --boot-disk-size=30GB \
  --scopes=cloud-platform --tags=glassbox

echo "==> Opening firewall for the app (tcp:8000)"
gcloud compute firewall-rules create glassbox-api --project="$PROJECT" \
  --allow=tcp:8000 --target-tags=glassbox --source-ranges=0.0.0.0/0 2>/dev/null || true

echo "==> Granting the VM's service account Vertex AI access"
VM_SA=$(gcloud compute instances describe "$VM_NAME" --project="$PROJECT" --zone="$ZONE" \
  --format='value(serviceAccounts[0].email)')
gcloud projects add-iam-policy-binding "$PROJECT" \
  --member="serviceAccount:${VM_SA}" --role="roles/aiplatform.user" >/dev/null

echo "==> Installing Docker + deploying Glassbox (production) on the VM"
gcloud compute ssh "$VM_NAME" --project="$PROJECT" --zone="$ZONE" --command="
  set -e
  command -v docker >/dev/null || { curl -fsSL https://get.docker.com | sudo sh; }
  sudo docker rm -f glassbox-ai-service 2>/dev/null || true
  rm -rf ~/glassbox && git clone '${REPO_URL}' ~/glassbox
  sudo docker build -f ~/glassbox/ai-service/Dockerfile -t glassbox-ai-service ~/glassbox
  sudo docker run -d --name glassbox-ai-service --restart unless-stopped -p 8000:8000 \
    -e GCP_PROJECT_ID='${PROJECT}' -e GEMINI_LOCATION='${GEMINI_LOCATION}' \
    -e GEMINI_MODEL='${GEMINI_MODEL}' -e GEMINI_THINKING_BUDGET=0 \
    -e DEPLOY_ENV=production \
    -e OTEL_EXPORTER_OTLP_ENDPOINT='${OTLP_ENDPOINT}' -e OTEL_SERVICE_NAME=ai-service \
    glassbox-ai-service
"

IP=$(gcloud compute instances describe "$VM_NAME" --project="$PROJECT" --zone="$ZONE" \
  --format='value(networkInterfaces[0].accessConfigs[0].natIP)')
echo ""
echo "==> Done. Production Glassbox: http://${IP}:8000/health"
echo "    Send prod traffic:"
echo "    curl http://${IP}:8000/ask -H 'content-type: application/json' \\"
echo "      -d '{\"question\":\"what is observability?\",\"scenario\":\"normal\"}'"
echo ""
echo "    Tear down when done:"
echo "    gcloud compute instances delete ${VM_NAME} --zone=${ZONE}"
