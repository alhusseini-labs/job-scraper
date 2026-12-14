"""Prefect orchestration flows for scheduled production ETL runs.

Install orchestration extra with: `pip install -e ".[orchestration]"`
"""

from __future__ import annotations

from typing import Any, Callable, List, Optional, Sequence, TypeVar

from pipeline.alerts import notify_if_needed
from pipeline.runner import PipelineExecutionReport, PipelineRunner

F = TypeVar("F", bound=Callable[..., Any])

try:
    from prefect import flow as _prefect_flow, task as _prefect_task
except ImportError:

    def _prefect_flow(*args: Any, **kwargs: Any) -> Callable[[F], F]:
        def decorator(fn: F) -> F:
            return fn

        return decorator

    def _prefect_task(*args: Any, **kwargs: Any) -> Callable[[F], F]:
        def decorator(fn: F) -> F:
            return fn

        return decorator


@_prefect_task(name="run-etl-batch", retries=1, retry_delay_seconds=30)
def run_etl_task(
    *,
    sites: Optional[Sequence[str]] = None,
    pages: int = 1,
    export_csv: bool = False,
    export_parquet: bool = False,
    mark_stale: bool = True,
    database_url: Optional[str] = None,
    runner: Optional[PipelineRunner] = None,
) -> PipelineExecutionReport:
    """Execute one ETL batch through PipelineRunner."""
    active_runner = runner or PipelineRunner()
    return active_runner.run(
        sites=sites,
        pages=pages,
        export_csv=export_csv,
        export_parquet=export_parquet,
        mark_stale=mark_stale,
        database_url=database_url,
    )


@_prefect_task(name="dispatch-drift-alerts")
def alert_task(
    report: PipelineExecutionReport,
    *,
    webhook_url: Optional[str] = None,
) -> List[str]:
    """Evaluate drift/failure alerts and send webhook notification if configured."""
    return notify_if_needed(report, webhook_url=webhook_url)


@_prefect_flow(name="mena-job-scraper-etl")
def etl_pipeline_flow(
    *,
    sites: Optional[Sequence[str]] = None,
    pages: int = 1,
    export_csv: bool = False,
    export_parquet: bool = True,
    mark_stale: bool = True,
    database_url: Optional[str] = None,
    webhook_url: Optional[str] = None,
    runner: Optional[PipelineRunner] = None,
) -> PipelineExecutionReport:
    """Top-level Prefect flow for scheduled production MENA job ingestion."""
    report = run_etl_task(
        sites=sites,
        pages=pages,
        export_csv=export_csv,
        export_parquet=export_parquet,
        mark_stale=mark_stale,
        database_url=database_url,
        runner=runner,
    )
    alert_task(report, webhook_url=webhook_url)
    return report
