"""Unit tests for production ops: Playwright BrowserFetcher, drift alerts, and Prefect flows."""

from __future__ import annotations

import builtins

import pytest

from core.exceptions import ScraperError
from core.models import PipelineRun
from extract.utils.browser import BrowserFetcher
from load.database import DatabaseLoader
import pipeline.alerts as alerts_module
from pipeline.flows import etl_pipeline_flow
from pipeline.runner import PipelineExecutionReport, PipelineRunner, SiteRunSummary


def test_browser_fetcher_raises_helpful_error_when_playwright_missing(monkeypatch):
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name.startswith("playwright"):
            raise ImportError("No module named 'playwright'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)

    fetcher = BrowserFetcher()
    with pytest.raises(ScraperError, match="Playwright is required"):
        fetcher.fetch("https://example.com/jobs")


def test_evaluate_run_alerts_detects_partial_and_zero_yield():
    healthy = PipelineExecutionReport(
        run=PipelineRun(run_id="run_ok", status="success", jobs_loaded=10),
        site_summaries=[SiteRunSummary(site="drjobs", status="success", extracted=10)],
    )
    assert alerts_module.evaluate_run_alerts(healthy) == []

    unhealthy = PipelineExecutionReport(
        run=PipelineRun(
            run_id="run_warn",
            status="partial",
            errors_count=1,
            errors=["wuzzuf: 403 Forbidden"],
        ),
        site_summaries=[
            SiteRunSummary(site="drjobs", status="empty"),
            SiteRunSummary(site="wuzzuf", status="failed", error="403 Forbidden"),
        ],
    )
    messages = alerts_module.evaluate_run_alerts(unhealthy)
    assert len(messages) == 2
    assert any("partial" in msg for msg in messages)
    assert any("Zero-yield alert" in msg for msg in messages)


def test_etl_pipeline_flow_runs_and_dispatches_webhook_alert_on_empty(monkeypatch, tmp_path):
    posted = []

    class _FakeResp:
        def raise_for_status(self):
            return None

    def fake_post(url, json=None, timeout=10.0):
        posted.append((url, json))
        return _FakeResp()

    monkeypatch.setattr(alerts_module.requests, "post", fake_post)

    class _EmptyScraper:
        def scrape(self, pages=1):
            return []

    db_url = f"sqlite:///{(tmp_path / 'flow.db').as_posix()}"
    loader = DatabaseLoader(db_url)
    runner = PipelineRunner(
        db_loader=loader,
        data_dir=tmp_path / "data",
        scraper_factory=lambda site, site_config=None: _EmptyScraper(),
        site_config_getter=lambda site: {"enabled": True},
    )

    report = etl_pipeline_flow(
        sites=["drjobs"],
        pages=1,
        export_parquet=False,
        webhook_url="https://hooks.example.test/alerts",
        runner=runner,
    )

    assert report.run.status == "success"
    assert len(posted) == 1
    url, payload = posted[0]
    assert url == "https://hooks.example.test/alerts"
    assert payload["run_id"] == report.run.run_id
    assert any("Zero-yield alert" in alert for alert in payload["alerts"])
    loader.dispose()
