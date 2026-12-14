"""FastAPI application serving the REST API and built-in Web Dashboard."""

from __future__ import annotations

import logging
import os
from pathlib import Path
import threading
from typing import Callable, Dict, List, Optional

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from api.demo_seed import seed_demo_data_if_empty
from api.repository import JobQueryRepository
from api.schemas import (
    AnalyticsResponse,
    JobDetailResponse,
    JobsPageResponse,
    PipelineRunRequest,
    PipelineRunResponse,
    PipelineTriggerResponse,
    SiteInfoResponse,
)
from core.config import get_config_loader
from extract.registry import list_registered_scrapers
from load.database import DatabaseLoader
from pipeline.alerts import notify_if_needed
from pipeline.runner import PipelineRunner

logger = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).parent / "static"


def create_app(
    *,
    database_url: Optional[str] = None,
    runner_factory: Optional[Callable[[], PipelineRunner]] = None,
) -> FastAPI:
    """Create and configure the FastAPI web application."""
    application = FastAPI(
        title="MENA Job Scraper API",
        description="Production ETL API & Web Dashboard for Middle East job listings.",
        version="0.1.0",
    )

    loader = DatabaseLoader(database_url=database_url)
    loader.init_schema()
    if os.getenv("JOB_SCRAPER_SEED_DEMO", "false").lower() == "true":
        seed_demo_data_if_empty(loader)
    repo = JobQueryRepository(loader)

    pipeline_lock = threading.Lock()
    state: Dict[str, object] = {"running": False, "last_error": None}

    def _get_runner() -> PipelineRunner:
        if runner_factory is not None:
            return runner_factory()
        return PipelineRunner(db_loader=loader)

    def _execute_pipeline_bg(req: PipelineRunRequest) -> None:
        try:
            runner = _get_runner()
            report = runner.run(
                sites=req.sites,
                pages=req.pages,
                export_csv=req.export_csv,
                export_parquet=req.export_parquet,
                mark_stale=req.mark_stale,
            )
            notify_if_needed(report)
            state["last_error"] = None
        except Exception as exc:  # pragma: no cover - defensive guard
            logger.exception("Background pipeline run crashed: %s", exc)
            state["last_error"] = str(exc)
        finally:
            state["running"] = False

    if STATIC_DIR.exists():
        application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @application.get("/", include_in_schema=False)
    def serve_dashboard() -> FileResponse:
        index_file = STATIC_DIR / "index.html"
        if not index_file.exists():
            raise HTTPException(status_code=404, detail="Dashboard UI not found")
        return FileResponse(index_file)

    @application.get("/api/health")
    def health() -> Dict[str, object]:
        return {
            "status": "ok",
            "pipeline_running": bool(state["running"]),
            "active_jobs": loader.count_active_jobs(),
        }

    @application.get("/api/jobs", response_model=JobsPageResponse)
    def list_jobs(
        q: Optional[str] = Query(default=None, description="Keyword search"),
        country: Optional[str] = Query(default=None, description="ISO country code (e.g. AE, EG)"),
        city: Optional[str] = Query(default=None),
        seniority: Optional[str] = Query(default=None),
        remote: Optional[bool] = Query(default=None),
        skill: Optional[str] = Query(default=None),
        source: Optional[str] = Query(default=None),
        active_only: bool = Query(default=True),
        limit: int = Query(default=24, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
    ) -> JobsPageResponse:
        items, total = repo.search_jobs(
            q=q,
            country=country,
            city=city,
            seniority=seniority,
            is_remote=remote,
            skill=skill,
            source=source,
            active_only=active_only,
            limit=limit,
            offset=offset,
        )
        return JobsPageResponse(total=total, limit=limit, offset=offset, items=items)

    @application.get("/api/jobs/{job_id}", response_model=JobDetailResponse)
    def get_job(job_id: str) -> JobDetailResponse:
        job = repo.get_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")
        return job

    @application.get("/api/analytics", response_model=AnalyticsResponse)
    def analytics() -> AnalyticsResponse:
        return repo.get_analytics()

    @application.get("/api/sites", response_model=List[SiteInfoResponse])
    def list_sites() -> List[SiteInfoResponse]:
        registered = set(list_registered_scrapers())
        raw_sites = get_config_loader().load_sites_config()
        results: List[SiteInfoResponse] = []
        for name, cfg in sorted(raw_sites.items()):
            results.append(
                SiteInfoResponse(
                    name=name,
                    registered=name in registered,
                    enabled=bool(cfg.get("enabled", False)),
                    fetch_mode=str(cfg.get("fetch_mode", "http")),
                    base_url=str(cfg.get("base_url", "")),
                    rate_limit=int(cfg.get("rate_limit", 10)),
                )
            )
        return results

    @application.get("/api/runs", response_model=List[PipelineRunResponse])
    def list_runs(limit: int = Query(default=20, ge=1, le=100)) -> List[PipelineRunResponse]:
        return repo.get_recent_runs(limit=limit)

    @application.post(
        "/api/pipeline/run",
        response_model=PipelineTriggerResponse,
        status_code=202,
    )
    def trigger_pipeline(
        req: PipelineRunRequest,
        background_tasks: BackgroundTasks,
    ) -> PipelineTriggerResponse:
        with pipeline_lock:
            if state["running"]:
                raise HTTPException(
                    status_code=409,
                    detail="A pipeline run is already in progress.",
                )
            runner = _get_runner()
            resolved_sites = runner.resolve_target_sites(req.sites)
            if not resolved_sites:
                raise HTTPException(
                    status_code=400,
                    detail="No enabled and registered sites available to run.",
                )
            state["running"] = True

        background_tasks.add_task(_execute_pipeline_bg, req)
        return PipelineTriggerResponse(
            accepted=True,
            message=f"Pipeline run queued for {', '.join(resolved_sites)}",
            sites=resolved_sites,
            pages=req.pages,
        )

    return application


app = create_app()
