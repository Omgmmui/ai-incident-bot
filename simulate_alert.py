#!/usr/bin/env python3
"""
simulate_alert.py — sends a fake PagerDuty webhook to your local bot.

Use this to test the full pipeline without needing a real PagerDuty account.

Usage:
  python scripts/simulate_alert.py
"""

import httpx
import json

PAYLOAD = {
    "messages": [
        {
            "event": "incident.triggered",
            "incident": {
                "id": "PT4KHLK",
                "title": "High error rate on payment-service (5xx > 15%)",
                "urgency": "critical",
                "status": "triggered",
                "created_at": "2026-03-15T03:14:00Z",
                "html_url": "https://acme.pagerduty.com/incidents/PT4KHLK",
                "service": {
                    "summary": "payment-service"
                },
                "body": {
                    "details": "HTTP 5xx error rate exceeded 15% threshold. Alert fired at 03:14 UTC. Last deploy was 47 minutes ago by user @alice. Service handles ~2,000 req/min."
                }
            }
        }
    ]
}

def main():
    url = "http://localhost:8000/webhook/pagerduty"
    print(f"Sending test webhook to {url}...")
    print(f"Payload:\n{json.dumps(PAYLOAD, indent=2)}\n")

    try:
        resp = httpx.post(url, json=PAYLOAD, timeout=10.0)
        print(f"Response: {resp.status_code} — {resp.json()}")
        print("\n✓ Check your Slack channel and bot logs for the analysis.")
    except httpx.ConnectError:
        print("✗ Could not connect — is the bot running? Try: uvicorn bot.main:app --reload")

if __name__ == "__main__":
    main()
