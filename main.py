"""
AI Incident Response Bot — main entry point.

Flow:
  1. PagerDuty sends a webhook to POST /webhook/pagerduty
  2. We query Prometheus for relevant metrics around the alert
  3. We send the alert + metrics to Claude API for root-cause analysis
  4. We post the AI-generated hypothesis + runbook to Slack

Run locally:
  uvicorn bot.main:app --reload --port 8000
"""

import hmac
import hashlib
import logging
from fastapi import FastAPI, Request, HTTPException, BackgroundTasks

from bot.pagerduty import parse_pagerduty_webhook
from bot.prometheus import fetch_metrics_for_alert
from bot.claude_analyst import generate_incident_analysis
from bot.slack_poster import post_incident_to_slack
from bot.config import settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(title="AI Incident Response Bot", version="1.0.0")


@app.get("/health")
async def health():
    return {"status": "healthy", "version": "1.0.0"}


@app.post("/webhook/pagerduty")
async def pagerduty_webhook(request: Request, background_tasks: BackgroundTasks):
    """
    Receives PagerDuty webhook, validates the signature, and kicks off
    the incident analysis pipeline in the background.
    """
    body = await request.body()

    # Validate PagerDuty webhook signature so we only process real alerts
    _verify_pagerduty_signature(request, body)

    payload = await request.json()
    background_tasks.add_task(handle_incident, payload)

    # Return 200 immediately — PagerDuty expects a fast response
    return {"status": "received"}


async def handle_incident(payload: dict):
    """
    Core pipeline: parse → fetch metrics → analyse → post to Slack.
    Each step is logged so you can follow along in the terminal.
    """
    try:
        # Step 1: Parse the PagerDuty payload into a clean incident object
        logger.info("Parsing PagerDuty webhook...")
        incident = parse_pagerduty_webhook(payload)
        if not incident:
            logger.info("Ignoring non-trigger event")
            return

        logger.info(f"Incident received: {incident.title} [{incident.severity}]")

        # Step 2: Query Prometheus for context (CPU, memory, error rate, etc.)
        logger.info("Fetching Prometheus metrics...")
        metrics = await fetch_metrics_for_alert(incident)

        # Step 3: Send everything to Claude and get back a hypothesis + runbook
        logger.info("Sending to Claude API for analysis...")
        analysis = await generate_incident_analysis(incident, metrics)

        # Step 4: Post the full analysis to the Slack incident channel
        logger.info("Posting analysis to Slack...")
        await post_incident_to_slack(incident, metrics, analysis)

        logger.info(f"Incident {incident.id} handled successfully.")

    except Exception as e:
        logger.error(f"Error handling incident: {e}", exc_info=True)


def _verify_pagerduty_signature(request: Request, body: bytes):
    """Validates the X-PagerDuty-Signature header to prevent spoofed webhooks."""
    if not settings.pagerduty_webhook_secret:
        return  # Skip validation if secret not configured (local dev)

    signature_header = request.headers.get("X-PagerDuty-Signature", "")
    expected = hmac.new(
        settings.pagerduty_webhook_secret.encode(),
        body,
        hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(f"v1={expected}", signature_header):
        raise HTTPException(status_code=401, detail="Invalid signature")
