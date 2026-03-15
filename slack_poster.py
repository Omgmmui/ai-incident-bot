"""
Slack Poster — formats the incident analysis into a rich Slack Block Kit message
and posts it to the incident channel.

Block Kit builder (useful for prototyping): https://app.slack.com/block-kit-builder
"""

import httpx
import logging

from bot.config import settings
from bot.pagerduty import Incident
from bot.prometheus import IncidentMetrics
from bot.claude_analyst import IncidentAnalysis

logger = logging.getLogger(__name__)

CONFIDENCE_EMOJI = {
    "high": "🟢",
    "medium": "🟡",
    "low": "🔴",
}

SEVERITY_EMOJI = {
    "critical": "🚨",
    "high": "🔴",
    "error": "🔴",
    "warning": "🟡",
    "info": "🔵",
}


async def post_incident_to_slack(
    incident: Incident,
    metrics: IncidentMetrics,
    analysis: IncidentAnalysis,
):
    """Post the AI-generated incident analysis to Slack."""

    blocks = _build_blocks(incident, metrics, analysis)

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            "https://slack.com/api/chat.postMessage",
            headers={
                "Authorization": f"Bearer {settings.slack_bot_token}",
                "Content-Type": "application/json",
            },
            json={
                "channel": settings.slack_incident_channel,
                "text": f"[Incident] {incident.title}",  # Fallback for notifications
                "blocks": blocks,
            },
            timeout=10.0,
        )
        resp.raise_for_status()
        data = resp.json()

        if not data.get("ok"):
            logger.error(f"Slack API error: {data.get('error')}")
        else:
            logger.info(f"Posted to Slack channel {settings.slack_incident_channel}")


def _build_blocks(
    incident: Incident,
    metrics: IncidentMetrics,
    analysis: IncidentAnalysis,
) -> list[dict]:
    """
    Builds a structured Slack Block Kit message.
    Looks like a proper incident card, not a wall of text.
    """

    sev_emoji = SEVERITY_EMOJI.get(incident.severity.lower(), "⚠️")
    conf_emoji = CONFIDENCE_EMOJI.get(analysis.confidence, "🟡")
    immediate = "\n".join(f"• {s}" for s in analysis.immediate_steps)
    runbook = "\n".join(f"{i+1}. {s}" for i, s in enumerate(analysis.runbook))
    metrics_text = metrics.to_summary()

    return [
        # ── Header ───────────────────────────────────────────────────────────
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": f"{sev_emoji} Incident: {incident.title}",
            },
        },
        # ── Metadata row ─────────────────────────────────────────────────────
        {
            "type": "section",
            "fields": [
                {"type": "mrkdwn", "text": f"*Service:*\n{incident.service}"},
                {"type": "mrkdwn", "text": f"*Severity:*\n{incident.severity.upper()}"},
                {"type": "mrkdwn", "text": f"*Status:*\n{incident.status}"},
                {"type": "mrkdwn", "text": f"*Triggered:*\n{incident.triggered_at}"},
            ],
        },
        {"type": "divider"},
        # ── AI Hypothesis ─────────────────────────────────────────────────────
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*{conf_emoji} AI Hypothesis* _(confidence: {analysis.confidence})_\n\n{analysis.hypothesis}",
            },
        },
        {"type": "divider"},
        # ── Immediate steps ───────────────────────────────────────────────────
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*⚡ Immediate Steps*\n{immediate}",
            },
        },
        # ── Runbook ───────────────────────────────────────────────────────────
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*📋 Runbook*\n{runbook}",
            },
        },
        {"type": "divider"},
        # ── Metrics snapshot ─────────────────────────────────────────────────
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*📊 Metrics Snapshot*\n```{metrics_text}```",
            },
        },
        # ── Footer with link back to PagerDuty ───────────────────────────────
        {
            "type": "context",
            "elements": [
                {
                    "type": "mrkdwn",
                    "text": f"<{incident.html_url}|View in PagerDuty> · AI analysis by Claude · #100DaysOfDevOps Day 2",
                }
            ],
        },
    ]
