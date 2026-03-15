"""
PagerDuty webhook parser.

Converts the raw PagerDuty V3 webhook payload into a clean Incident dataclass
that the rest of the pipeline can work with.

PagerDuty webhook docs:
  https://developer.pagerduty.com/docs/ZG9jOjQ1MTg4ODQ0-overview
"""

from dataclasses import dataclass
from typing import Optional
import logging

logger = logging.getLogger(__name__)


@dataclass
class Incident:
    id: str
    title: str
    severity: str          # critical, error, warning, info
    service: str           # The PagerDuty service that fired
    status: str            # triggered, acknowledged, resolved
    triggered_at: str
    details: str           # Raw alert body — passed to Claude for context
    html_url: str          # Link to the PagerDuty incident


def parse_pagerduty_webhook(payload: dict) -> Optional[Incident]:
    """
    Parse a PagerDuty V3 webhook payload.

    We only act on 'trigger' events — acknowledgements and resolutions
    don't need AI analysis.

    Returns None if the event should be ignored.
    """
    try:
        # PagerDuty V3 wraps events in a 'messages' list
        messages = payload.get("messages", [])
        if not messages:
            # Try V2 format (older integrations)
            messages = [payload]

        for message in messages:
            event_type = message.get("event", "")

            # Only analyse new incidents, not acks or resolves
            if event_type != "incident.triggered":
                logger.info(f"Skipping event type: {event_type}")
                continue

            incident_data = message.get("incident", {})
            assignments = incident_data.get("assignments", [{}])
            service = incident_data.get("service", {})

            return Incident(
                id=incident_data.get("id", "unknown"),
                title=incident_data.get("title", "Unknown incident"),
                severity=incident_data.get("urgency", "high"),
                service=service.get("summary", "unknown-service"),
                status=incident_data.get("status", "triggered"),
                triggered_at=incident_data.get("created_at", ""),
                details=incident_data.get("body", {}).get("details", "No details provided"),
                html_url=incident_data.get("html_url", ""),
            )

        return None

    except Exception as e:
        logger.error(f"Failed to parse PagerDuty webhook: {e}")
        return None
