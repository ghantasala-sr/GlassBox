# SigNoz MCP Server (Stretch Goal)

The SigNoz **MCP (Model Context Protocol) server** lets you query your
telemetry in natural language from an MCP-aware client — e.g. asking
"what was the slowest request in the last hour?" instead of hand-building a
query. This is a **stretch goal**; the core app, dashboards, and alerts stand
on their own without it.

---

## 1. Enable it via Foundry

The SigNoz MCP server ships in the same Foundry bundle as SigNoz itself (see
[../signoz-setup.md](../signoz-setup.md)). It is declared in `casting.yaml`, so
`foundry install` provisions it alongside the SigNoz stack.

Confirm it is running:

```bash
docker ps | grep signoz-mcp
```

---

## 2. Connect an MCP client

Point an MCP-aware client (Claude Desktop, an IDE MCP integration, etc.) at the
MCP server endpoint exposed on the VM. A typical client config entry:

```json
{
  "mcpServers": {
    "signoz": {
      "url": "http://<VM-IP>:<mcp-port>",
      "description": "Self-hosted SigNoz telemetry for Glassbox"
    }
  }
}
```

The exact port is whatever `casting.yaml` maps for the MCP service — check
`docker ps` output. Restrict access to this port with a firewall rule scoped to
your own IP; it exposes your telemetry.

---

## 3. Example natural-language queries

Once connected, these map directly onto the signals Glassbox emits:

| Ask in natural language                                   | What it inspects                          |
| --------------------------------------------------------- | ----------------------------------------- |
| "What was the slowest `/ask` request in the last hour?"   | Traces, sorted by duration                |
| "Which session_id has cost the most so far?"              | `ai_cost_per_session_usd` metric          |
| "Show me any error logs for scenario=fail today."         | Structured JSON logs, filtered            |
| "What's the p95 latency for the slow scenario?"           | `ai_request_latency_ms` histogram         |

---

## 4. Why this is a nice-to-have, not the point

The dashboards and alerts already make Glassbox fully explainable to a human
reading the UI. The MCP server adds a conversational layer on top of the same
data — valuable, but strictly additive. If you are short on time before
submission, skip this and focus on the [dashboards](../../dashboards/) and
[alerts](../../alerts/README.md).
