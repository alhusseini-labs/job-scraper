"""End-to-end ETL pipeline orchestrator with per-site failure isolation."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence
import uuid

from core.config import get_enabled_sites, get_site_config
from core.exceptions import JobScraperError
from core.helpers import get_data_dir
from core.models import JobListing, PipelineRun
from extract.registry import create_scraper, list_registered_scrapers
from load.database import DatabaseLoader, LoadStats
from load.exporters import export_to_csv, export_to_parquet
from transform.pipeline import TransformPipeline

logger = logging.getLogger(__name__)


@dataclass
class SiteRunSummary:
    """Per-site execution result within a pipeline run."""

    site: str
    status: str  # "success" | "failed" | "empty"
    extracted: int = 0
    transformed: int = 0
    quarantined: int = 0
    duplicates_removed: int = 0
    loaded_inserted: int = 0
    loaded_updated: int = 0
    raw_path: Optional[Path] = None
    error: Optional[str] = None


@dataclass
class PipelineExecutionReport:
    """Complete result returned by PipelineRunner.run()."""

    run: PipelineRun
    site_summaries: List[SiteRunSummary] = field(default_factory=list)
    csv_path: Optional[Path] = None
    parquet_path: Optional[Path] = None


def write_jsonl(jobs: Sequence[JobListing], output_path: Path) -> Path:
    """Write a sequence of JobListing models as UTF-8 JSON Lines."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        for job in jobs:
            handle.write(json.dumps(job.model_dump(mode="json"), ensure_ascii=False))
            handle.write("\n")
    return output_path


def read_jsonl(input_path: Path) -> List[Dict[str, Any]]:
    """Read raw JSON Lines records from disk."""
    records: List[Dict[str, Any]] = []
    with input_path.open("r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                records.append(json.loads(stripped))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on line {line_no} of {input_path}: {exc}") from exc
    return records


class PipelineRunner:
    """Orchestrates Extract -> Transform -> Load across one or more job boards."""

    def __init__(
        self,
        *,
        db_loader: Optional[DatabaseLoader] = None,
        transform_pipeline: Optional[TransformPipeline] = None,
        data_dir: Optional[Path] = None,
        scraper_factory: Callable[..., Any] = create_scraper,
        site_config_getter: Callable[[str], Dict[str, Any]] = get_site_config,
    ) -> None:
        self._owns_loader = db_loader is None
        self.db_loader = db_loader
        self.transform_pipeline = transform_pipeline or TransformPipeline()
        self.data_dir = Path(data_dir) if data_dir is not None else get_data_dir()
        self._scraper_factory = scraper_factory
        self._site_config_getter = site_config_getter

    def resolve_target_sites(self, sites: Optional[Sequence[str]] = None) -> List[str]:
        """Resolve which sites to run (explicit list or all enabled & registered)."""
        if sites:
            return [s.strip().lower() for s in sites if s.strip()]
        registered = set(list_registered_scrapers())
        return [name for name in get_enabled_sites() if name in registered]

    def run(
        self,
        *,
        sites: Optional[Sequence[str]] = None,
        pages: int = 1,
        dry_run: bool = False,
        export_csv: bool = False,
        export_parquet: bool = False,
        mark_stale: bool = False,
        database_url: Optional[str] = None,
    ) -> PipelineExecutionReport:
        """Execute the full ETL pipeline with per-site failure isolation."""
        started_at = datetime.now(timezone.utc)
        run_id = f"run_{started_at.strftime('%Y%m%dT%H%M%SZ')}_{uuid.uuid4().hex[:8]}"
        target_sites = self.resolve_target_sites(sites)

        run = PipelineRun(
            run_id=run_id,
            start_time=started_at,
            status="running",
            scrapers_run=list(target_sites),
        )

        loader: Optional[DatabaseLoader] = None
        if not dry_run:
            loader = self.db_loader or DatabaseLoader(database_url=database_url)
            loader.init_schema()
            loader.record_pipeline_run(run)

        site_summaries: List[SiteRunSummary] = []
        all_clean_jobs: List[JobListing] = []
        date_part = started_at.strftime("%Y-%m-%d")

        if not target_sites:
            run.warnings.append("No enabled and registered sites resolved for pipeline run.")

        for site in target_sites:
            summary = self._run_single_site(
                site=site,
                pages=pages,
                run_id=run_id,
                date_part=date_part,
                dry_run=dry_run,
                loader=loader,
                mark_stale=mark_stale,
                all_clean_jobs=all_clean_jobs,
            )
            site_summaries.append(summary)
            run.jobs_extracted += summary.extracted
            run.jobs_transformed += summary.transformed
            run.jobs_loaded += summary.loaded_inserted + summary.loaded_updated
            if summary.error:
                run.errors.append(f"{site}: {summary.error}")
                run.errors_count += 1
            elif summary.status == "empty":
                run.warnings.append(f"{site}: zero listings extracted")

        csv_path: Optional[Path] = None
        parquet_path: Optional[Path] = None
        if not dry_run and all_clean_jobs:
            processed_dir = self.data_dir / "processed"
            if export_csv:
                csv_path = export_to_csv(all_clean_jobs, processed_dir / f"jobs_{date_part}.csv")
            if export_parquet:
                parquet_path = export_to_parquet(
                    all_clean_jobs,
                    processed_dir / "parquet",
                    partition_date=date_part,
                )

        run.end_time = datetime.now(timezone.utc)
        run.status = _compute_run_status(site_summaries)

        if loader is not None:
            loader.record_pipeline_run(run)
            if self._owns_loader and self.db_loader is None:
                loader.dispose()

        logger.info(
            "Pipeline %s finished with status=%s (extracted=%s, transformed=%s, loaded=%s)",
            run.run_id,
            run.status,
            run.jobs_extracted,
            run.jobs_transformed,
            run.jobs_loaded,
        )
        return PipelineExecutionReport(
            run=run,
            site_summaries=site_summaries,
            csv_path=csv_path,
            parquet_path=parquet_path,
        )

    def _run_single_site(
        self,
        *,
        site: str,
        pages: int,
        run_id: str,
        date_part: str,
        dry_run: bool,
        loader: Optional[DatabaseLoader],
        mark_stale: bool,
        all_clean_jobs: List[JobListing],
    ) -> SiteRunSummary:
        try:
            site_config = self._site_config_getter(site)
            scraper = self._scraper_factory(site, site_config=site_config)
            raw_jobs: List[JobListing] = scraper.scrape(pages=pages)
        except (JobScraperError, ValueError) as exc:
            logger.error("Extract failed for %s: %s", site, exc)
            return SiteRunSummary(site=site, status="failed", error=str(exc))

        if not raw_jobs:
            return SiteRunSummary(site=site, status="empty")

        raw_path: Optional[Path] = None
        if not dry_run:
            raw_path = (
                self.data_dir / "raw" / f"site={site}" / f"dt={date_part}" / f"{run_id}.jsonl"
            )
            write_jsonl(raw_jobs, raw_path)

        quarantine_path = (
            None
            if dry_run
            else (
                self.data_dir
                / "quarantine"
                / f"site={site}"
                / f"dt={date_part}"
                / f"{run_id}.jsonl"
            )
        )
        transform_result = self.transform_pipeline.transform_batch(
            raw_jobs,
            quarantine_path=quarantine_path,
        )
        clean_jobs = transform_result.jobs
        all_clean_jobs.extend(clean_jobs)

        load_stats = LoadStats()
        if not dry_run and loader is not None and clean_jobs:
            try:
                load_stats = loader.upsert_jobs(clean_jobs)
                if mark_stale:
                    loader.mark_stale_jobs_inactive(
                        site,
                        active_job_ids=[job.job_id for job in clean_jobs],
                    )
            except JobScraperError as exc:
                logger.error("Load failed for %s: %s", site, exc)
                return SiteRunSummary(
                    site=site,
                    status="failed",
                    extracted=len(raw_jobs),
                    transformed=len(clean_jobs),
                    quarantined=len(transform_result.quarantined),
                    duplicates_removed=transform_result.duplicates_removed,
                    raw_path=raw_path,
                    error=str(exc),
                )

        return SiteRunSummary(
            site=site,
            status="success",
            extracted=len(raw_jobs),
            transformed=len(clean_jobs),
            quarantined=len(transform_result.quarantined),
            duplicates_removed=transform_result.duplicates_removed,
            loaded_inserted=load_stats.inserted,
            loaded_updated=load_stats.updated,
            raw_path=raw_path,
        )


def _compute_run_status(summaries: Sequence[SiteRunSummary]) -> str:
    if not summaries:
        return "success"
    failed = sum(1 for s in summaries if s.status == "failed")
    if failed == 0:
        return "success"
    if failed == len(summaries):
        return "failed"
    return "partial"
