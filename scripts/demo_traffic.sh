#!/usr/bin/env bash
#
# Generate a realistic mix of Glassbox traffic to populate the SigNoz
# dashboards before a demo: mostly healthy "normal" requests, a few "slow"
# ones, and a couple of "fail" ones — across several sessions so the
# cost-per-session panel has something to rank.
#
# Usage:
#   ./scripts/demo_traffic.sh [BASE_URL]
#
# Example:
#   ./scripts/demo_traffic.sh http://localhost:8000
#   ./scripts/demo_traffic.sh http://<VM-IP>:8000

set -euo pipefail

BASE_URL="${1:-http://localhost:8000}"
ENDPOINT="${BASE_URL%/}/ask"

# A few sessions so cost accrues differently per session.
SESSIONS=("alice" "bob" "carol")

QUESTIONS=(
  "What is distributed tracing?"
  "Explain the difference between metrics and logs."
  "Why is p99 latency more useful than average latency?"
  "What is an error budget?"
  "How does OpenTelemetry propagate context?"
)

send() {
  local scenario="$1" session="$2" question="$3"
  # -m 10 so a "slow" (3s) request doesn't hang the script indefinitely.
  curl -s -m 10 -o /dev/null -w "%{http_code}" "$ENDPOINT" \
    -H 'content-type: application/json' \
    -d "{\"question\":\"${question}\",\"session_id\":\"${session}\",\"scenario\":\"${scenario}\"}" \
    || true
  echo "  <- scenario=${scenario} session=${session}"
}

echo "Sending demo traffic to ${ENDPOINT}"

# Healthy baseline traffic.
for i in $(seq 1 15); do
  session="${SESSIONS[$((RANDOM % ${#SESSIONS[@]}))]}"
  question="${QUESTIONS[$((RANDOM % ${#QUESTIONS[@]}))]}"
  send "normal" "$session" "$question"
done

# A few slow requests (drives latency panels + high-latency alert).
for i in $(seq 1 3); do
  send "slow" "bob" "Why did this take so long?"
done

# A couple of failures (drives error-rate panel + error alert + log alert).
for i in $(seq 1 2); do
  send "fail" "carol" "This one is designed to fail."
done

echo "Done. Open the SigNoz dashboard to see the results."
