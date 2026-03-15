# AI Incident Response Bot

> **#100DaysOfDevOps — Day 2**
> A Slack bot that receives PagerDuty alerts, queries Prometheus for context, and uses Claude AI to generate a root-cause hypothesis and runbook — automatically posted to your incident channel.

![CI](https://github.com/YOUR_GITHUB_USERNAME/ai-incident-bot/actions/workflows/ci.yml/badge.svg)

---

## What this project does

When a PagerDuty alert fires, this bot automatically:

```
PagerDuty alert fires
        │
        ▼
POST /webhook/pagerduty
        │
        ├─ Parse alert (service, severity, details)
        │
        ├─ Query Prometheus for context
        │     • HTTP error rate
        │     • p99 latency
        │     • CPU / memory
        │     • Pod restarts
        │
        ├─ Send everything to Claude API
        │     "Given this alert + these metrics, what's the root cause?"
        │
        └─ Post AI analysis to Slack #incidents
              • Root-cause hypothesis
              • Confidence level
              • Immediate steps
              • Full runbook
```

**No more waking up with zero context.** The bot does the first 10 minutes of incident triage for you.

---

## Example Slack output

```
🚨 Incident: High error rate on payment-service (5xx > 15%)

Service: payment-service    Severity: CRITICAL
Status: triggered           Triggered: 2026-03-15T03:14:00Z

──────────────────────────────────────────────────────
🟡 AI Hypothesis (confidence: high)

The spike in 5xx errors correlates with the deploy 47 minutes ago.
The p99 latency increase to 4.2s and pod restart count of 3 suggest
a memory leak or connection pool exhaustion introduced in the latest release.

⚡ Immediate Steps
• Roll back the last deploy via ArgoCD
• Check for OOMKilled events: kubectl describe pods -n payment
• Review connection pool settings in the new config

📋 Runbook
1. Check pod logs: kubectl logs -n payment -l app=payment-service --tail=100
2. Look for OOMKilled: kubectl get events -n payment --sort-by=.lastTimestamp
3. Compare config between current and previous deploy
4. If memory > 90%, restart pods: kubectl rollout restart deploy/payment-service
5. Escalate to backend team if not resolved in 20 min

📊 Metrics Snapshot
  • HTTP error rate (5xx): 16.43 %
  • p99 request latency: 4.21 s
  • CPU usage: 34.10 %
  • Memory usage: 891.20 MB
  • Pod restarts (last hour): 3.00 restarts
```

---

## Stack

| Layer | Tool |
|---|---|
| Bot framework | Python / FastAPI |
| AI | Anthropic Claude API |
| Alerting | PagerDuty webhooks |
| Metrics | Prometheus |
| Notifications | Slack Block Kit |
| Container | Docker |
| Local dev | Docker Compose + ngrok |

---

## Project structure

```
ai-incident-bot/
├── .github/workflows/ci.yml      # Lint + Docker build check
├── bot/
│   ├── main.py                   # FastAPI app + webhook handler
│   ├── config.py                 # Settings from environment
│   ├── pagerduty.py              # Parse PagerDuty V3 webhooks
│   ├── prometheus.py             # Fetch metrics for affected service
│   ├── claude_analyst.py         # Claude API — root cause + runbook
│   └── slack_poster.py           # Format + post to Slack
├── prometheus/
│   └── prometheus.yml            # Local Prometheus config
├── scripts/
│   └── simulate_alert.py         # Send a fake webhook for testing
├── Dockerfile
├── docker-compose.yml            # Bot + Prometheus + ngrok
├── requirements.txt
└── .env.example
```

---

## Getting started

### 1. Clone and configure

```bash
git clone https://github.com/YOUR_GITHUB_USERNAME/ai-incident-bot
cd ai-incident-bot
cp .env.example .env
```

Open `.env` and fill in:
- `ANTHROPIC_API_KEY` — get one at [console.anthropic.com](https://console.anthropic.com)
- `SLACK_BOT_TOKEN` — create a Slack app at [api.slack.com/apps](https://api.slack.com/apps), add `chat:write` scope
- `SLACK_INCIDENT_CHANNEL` — the channel name (e.g. `#incidents`)

### 2. Run locally

```bash
# Start the bot + Prometheus + ngrok
docker compose up

# In a second terminal, send a test alert
python scripts/simulate_alert.py
```

Watch your Slack channel. The full analysis should appear within a few seconds.

### 3. Connect PagerDuty

1. Open the ngrok web UI at `http://localhost:4040` — copy your public URL
2. In PagerDuty: **Integrations → Generic Webhooks (V3)**
3. Set the endpoint URL to: `https://YOUR-NGROK-URL/webhook/pagerduty`
4. Fire a test incident — the bot will analyse it and post to Slack

---

## Concepts you'll learn building this

- **Webhook handling** — receiving and validating external HTTP callbacks
- **Async Python** — using `asyncio` + `httpx` for non-blocking API calls
- **Prometheus queries** — PromQL basics for SRE signals
- **LLM prompt engineering** — structuring prompts to get consistent, parseable output
- **Slack Block Kit** — building rich, structured Slack messages
- **Docker Compose** — orchestrating a multi-service local dev environment

---

## What's next (Day 3+)

- [ ] Add a `/resolve` Slack command to close incidents from Slack
- [ ] Store incident history in SQLite and use it as context for future alerts
- [ ] Add Loki log fetching alongside Prometheus metrics
- [ ] Deploy to Kubernetes and hook up to a real Prometheus stack

---

## Author

Built as part of [#100DaysOfDevOps](https://www.linkedin.com/search/results/content/?keywords=%23100DaysOfDevOps).
