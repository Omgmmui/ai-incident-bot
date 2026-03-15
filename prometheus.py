"""
Prometheus metrics fetcher.

When an incident fires, we automatically query Prometheus for relevant
signals around the affected service: error rate, latency, CPU, memory.

This context is passed to Claude so it can make informed hypotheses
rather than generic guesses.
"""

import httpx
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional

from bot.config import settings
from bot.pagerduty import Incident

logger = logging.getLogger(__name__)


@dataclass
class MetricSnapshot:
    """A single metric query result."""
    name: str
    query: str
    value: Optional[str] = None
    unit: str = ""
    status: str = "ok"   # ok | error | no_data


@dataclass
class IncidentMetrics:
    """All metrics collected for a given incident."""
    service: str
    window_minutes: int
    snapshots: list[MetricSnapshot] = field(default_factory=list)

    def to_summary(self) -> str:
        """Formats metrics into a readable string for the Claude prompt."""
        lines = [f"Metrics for service '{self.service}' (last {self.window_minutes} min):"]
        for s in self.snapshots:
            if s.status == "ok" and s.value:
                lines.append(f"  • {s.name}: {s.value} {s.unit}")
            elif s.status == "no_data":
                lines.append(f"  • {s.name}: no data")
            else:
                lines.append(f"  • {s.name}: query failed")
        return "\n".join(lines)


async def fetch_metrics_for_alert(incident: Incident) -> IncidentMetrics:
    """
    Queries Prometheus for a set of standard SRE signals for the affected service.

    We use the service name from PagerDuty as a label selector.
    Adjust the queries below to match your actual Prometheus label schema.
    """
    service = incident.service
    window = settings.max_metrics_age_minutes

    # The queries we run for every incident
    # Adjust these to match your Prometheus label names
    queries = [
        MetricSnapshot(
            name="HTTP error rate (5xx)",
            query=f'sum(rate(http_requests_total{{service="{service}",status=~"5.."}}[{window}m])) / sum(rate(http_requests_total{{service="{service}"}}[{window}m])) * 100',
            unit="%"
        ),
        MetricSnapshot(
            name="p99 request latency",
            query=f'histogram_quantile(0.99, sum(rate(http_request_duration_seconds_bucket{{service="{service}"}}[{window}m])) by (le))',
            unit="s"
        ),
        MetricSnapshot(
            name="CPU usage",
            query=f'avg(rate(container_cpu_usage_seconds_total{{container="{service}"}}[{window}m])) * 100',
            unit="%"
        ),
        MetricSnapshot(
            name="Memory usage",
            query=f'avg(container_memory_working_set_bytes{{container="{service}"}}) / 1024 / 1024',
            unit="MB"
        ),
        MetricSnapshot(
            name="Pod restarts (last hour)",
            query=f'sum(increase(kube_pod_container_status_restarts_total{{container="{service}"}}[1h]))',
            unit="restarts"
        ),
        MetricSnapshot(
            name="Active connections",
            query=f'sum(http_connections_active{{service="{service}"}})',
            unit=""
        ),
    ]

    metrics = IncidentMetrics(service=service, window_minutes=window)

    async with httpx.AsyncClient(base_url=settings.prometheus_url, timeout=10.0) as client:
        for snapshot in queries:
            try:
                resp = await client.get(
                    "/api/v1/query",
                    params={"query": snapshot.query}
                )
                resp.raise_for_status()
                data = resp.json()

                results = data.get("data", {}).get("result", [])
                if results:
                    raw_value = results[0]["value"][1]
                    snapshot.value = f"{float(raw_value):.2f}"
                    snapshot.status = "ok"
                else:
                    snapshot.status = "no_data"

            except Exception as e:
                logger.warning(f"Prometheus query failed for '{snapshot.name}': {e}")
                snapshot.status = "error"

            metrics.snapshots.append(snapshot)

    return metrics
