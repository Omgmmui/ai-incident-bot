"""
Claude Analyst — the AI brain of the incident bot.

Takes a structured incident + Prometheus metrics snapshot and returns:
  1. Root-cause hypothesis (what likely caused this)
  2. Immediate mitigation steps (what to do right now)
  3. A draft runbook (step-by-step investigation guide)
  4. Confidence level + reasoning

We use Claude claude-sonnet-4-20250514 for the best balance of speed and quality
during a live incident — you don't want to wait 30s for a response at 3am.
"""

import anthropic
import logging
from dataclasses import dataclass

from bot.config import settings
from bot.pagerduty import Incident
from bot.prometheus import IncidentMetrics

logger = logging.getLogger(__name__)

client = anthropic.Anthropic(api_key=settings.anthropic_api_key)


@dataclass
class IncidentAnalysis:
    hypothesis: str
    confidence: str        # high / medium / low
    immediate_steps: list[str]
    runbook: list[str]
    raw_response: str


async def generate_incident_analysis(
    incident: Incident,
    metrics: IncidentMetrics
) -> IncidentAnalysis:
    """
    Sends incident context to Claude and parses the structured response.
    """

    prompt = _build_prompt(incident, metrics)
    logger.info("Calling Claude API...")

    try:
        message = client.messages.create(
            model=settings.claude_model,
            max_tokens=1024,
            messages=[
                {"role": "user", "content": prompt}
            ],
            system=_system_prompt()
        )

        raw = message.content[0].text
        return _parse_response(raw)

    except Exception as e:
        logger.error(f"Claude API call failed: {e}")
        # Return a fallback analysis so Slack still gets a useful message
        return IncidentAnalysis(
            hypothesis="AI analysis unavailable — investigate manually.",
            confidence="low",
            immediate_steps=["Check service logs", "Verify recent deployments", "Check downstream dependencies"],
            runbook=["Review Prometheus dashboards", "Check recent deploy history", "Escalate if unresolved in 15 min"],
            raw_response=str(e)
        )


def _system_prompt() -> str:
    return """You are an expert SRE (Site Reliability Engineer) assistant.
When given an incident alert and relevant metrics, you analyse the situation
and provide a concise, actionable response.

Always respond in this exact format:

HYPOTHESIS:
<1-3 sentences on the most likely root cause>

CONFIDENCE: <high|medium|low>

IMMEDIATE STEPS:
- <step 1>
- <step 2>
- <step 3>

RUNBOOK:
1. <investigation step 1>
2. <investigation step 2>
3. <investigation step 3>
4. <investigation step 4>
5. <escalation criteria>

Be specific. Cite the metrics when relevant. Avoid vague advice like "check the logs" —
instead say "check the logs for OOMKilled events in the last 30 minutes".
"""


def _build_prompt(incident: Incident, metrics: IncidentMetrics) -> str:
    return f"""## Incident Alert

**Title:** {incident.title}
**Service:** {incident.service}
**Severity:** {incident.severity}
**Triggered at:** {incident.triggered_at}
**Details:** {incident.details}

---

## Prometheus Metrics

{metrics.to_summary()}

---

Please analyse this incident and provide your hypothesis, immediate steps, and runbook.
"""


def _parse_response(raw: str) -> IncidentAnalysis:
    """
    Parses Claude's structured response into an IncidentAnalysis object.
    Falls back gracefully if the format is unexpected.
    """
    lines = raw.strip().split("\n")

    hypothesis = ""
    confidence = "medium"
    immediate_steps = []
    runbook = []

    current_section = None

    for line in lines:
        line = line.strip()
        if not line:
            continue

        if line.startswith("HYPOTHESIS:"):
            current_section = "hypothesis"
            text = line.replace("HYPOTHESIS:", "").strip()
            if text:
                hypothesis = text
        elif line.startswith("CONFIDENCE:"):
            conf_raw = line.replace("CONFIDENCE:", "").strip().lower()
            confidence = conf_raw if conf_raw in ("high", "medium", "low") else "medium"
            current_section = None
        elif line.startswith("IMMEDIATE STEPS:"):
            current_section = "immediate"
        elif line.startswith("RUNBOOK:"):
            current_section = "runbook"
        elif current_section == "hypothesis" and not line.startswith("#"):
            hypothesis += " " + line
        elif current_section == "immediate" and line.startswith("-"):
            immediate_steps.append(line.lstrip("- ").strip())
        elif current_section == "runbook" and line[0].isdigit():
            step = line.split(".", 1)[-1].strip()
            runbook.append(step)

    return IncidentAnalysis(
        hypothesis=hypothesis.strip() or "Unable to determine root cause from available data.",
        confidence=confidence,
        immediate_steps=immediate_steps or ["Review service logs", "Check recent deployments"],
        runbook=runbook or ["Escalate to on-call engineer"],
        raw_response=raw
    )
