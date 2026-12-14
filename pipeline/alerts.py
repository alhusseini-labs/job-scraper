"""Drift detection and webhook alerting for production pipeline runs."""

from __future__ import annotations

import logging
from typing import List, Optional, Sequence

import requests

from core.config import get_app_config
from pipeline.runner import PipelineExecutionReport

logger = logging.getLogger(__name__)


def evaluate_run_alerts(report: PipelineExecutionReport) -> List[str]:
    """Return human-readable alert messages for failed, partial, or zero-yield runs."""
    alerts: List[str] = []
    run = report.run

    if run.status in ("failed", "partial"):
        alerts.append(
            f"Pipeline run {run.run_id} finished with status={run.status} "
            f"(errors={run.errors_count}): {'; '.join(run.errors)}"
        )

    for summary in report.site_summaries:
        if summary.status == "empty":
            alerts.append(
                f"Zero-yield alert for site '{summary.site}' in {run.run_id}: "
                "markup may have changed or site returned no results."
            )

    return alerts


def send_webhook_alert(
    webhook_url: str,
    messages: Sequence[str],
    *,
    run_id: str,
    status: str,
    timeout: float = 10.0,
) -> bool:
    """Post alert payload to a Slack/Discord/generic webhook URL."""
    if not webhook_url or not messages:
        return False

    payload = {
        "text": f"[job-scraper] {status.upper()} ({run_id})\n" + "\n".join(messages),
        "run_id": run_id,
        "status": status,
        "alerts": list(messages),
    }
    try:
        response = requests.post(webhook_url, json=payload, timeout=timeout)
        response.raise_for_status()
        return True
    except requests.RequestException as exc:
        logger.error("Failed to deliver webhook alert for %s: %s", run_id, exc)
        return False


def notify_if_needed(
    report: PipelineExecutionReport,
    *,
    webhook_url: Optional[str] = None,
) -> List[str]:
    """Evaluate alerts for a pipeline report and dispatch webhook if configured."""
    alerts = evaluate_run_alerts(report)
    if not alerts:
        return []

    target_url = webhook_url if webhook_url is not None else get_app_config().alert_webhook_url
    if target_url:
        send_webhook_alert(
            target_url,
            alerts,
            run_id=report.run.run_id,
            status=report.run.status,
        )
    else:
        logger.warning("Pipeline alerts triggered (no webhook configured): %s", alerts)

    return alerts
