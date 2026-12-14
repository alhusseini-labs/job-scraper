"""CLI implementation for the job scraper ETL pipeline."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import List, Optional

import click

from core.config import get_enabled_sites, get_site_config
from core.exceptions import JobScraperError
from core.helpers import get_data_dir
from core.models import JobListing
from extract.registry import create_scraper, list_registered_scrapers
from load.database import DatabaseLoader
from load.exporters import export_to_csv, export_to_parquet
from pipeline.runner import PipelineRunner, read_jsonl, write_jsonl
from transform.pipeline import TransformPipeline


@click.group()
def cli() -> None:
    """Command line interface for the job scraper ETL pipeline."""


@cli.command("sites")
def list_sites() -> None:
    """List registered and enabled job-board adapters."""
    registered = set(list_registered_scrapers())
    enabled = set(get_enabled_sites())
    all_names = sorted(registered | enabled)
    for name in all_names:
        reg_status = "registered" if name in registered else "unimplemented"
        en_status = "enabled" if name in enabled else "disabled"
        click.echo(f"{name:15s} | {reg_status:13s} | {en_status}")


@cli.command()
@click.option("--all", "all_sites", is_flag=True, help="Run pipeline for all enabled sites")
@click.option("--sites", default=None, help="Comma-separated site keys (e.g. drjobs,wuzzuf)")
@click.option("--pages", type=click.IntRange(min=1), default=1, show_default=True)
@click.option("--dry-run", is_flag=True, help="Extract and transform without writing to DB/disk")
@click.option("--export-csv", is_flag=True, help="Also export processed batch to CSV")
@click.option("--export-parquet", is_flag=True, help="Also export processed batch to Parquet")
@click.option("--mark-stale", is_flag=True, help="Deactivate previously active jobs not seen")
@click.option("--db-url", default=None, help="Override database connection URL")
def pipeline(
    all_sites: bool,
    sites: Optional[str],
    pages: int,
    dry_run: bool,
    export_csv: bool,
    export_parquet: bool,
    mark_stale: bool,
    db_url: Optional[str],
) -> None:
    """Run the full Extract -> Transform -> Load pipeline."""
    site_list: Optional[List[str]] = None
    if sites and not all_sites:
        site_list = [item.strip() for item in sites.split(",") if item.strip()]

    runner = PipelineRunner()
    report = runner.run(
        sites=site_list,
        pages=pages,
        dry_run=dry_run,
        export_csv=export_csv,
        export_parquet=export_parquet,
        mark_stale=mark_stale,
        database_url=db_url,
    )
    run = report.run
    click.echo(
        f"Run {run.run_id} | status={run.status} | extracted={run.jobs_extracted} "
        f"| transformed={run.jobs_transformed} | loaded={run.jobs_loaded}"
    )
    if report.csv_path:
        click.echo(f"CSV exported to {report.csv_path}")
    if report.parquet_path:
        click.echo(f"Parquet exported to {report.parquet_path}")
    if run.status == "failed":
        raise click.ClickException("Pipeline run failed: " + "; ".join(run.errors))


@cli.command()
@click.option(
    "--input",
    "input_path",
    required=True,
    type=click.Path(path_type=Path, exists=True, dir_okay=False),
    help="Input raw JSONL file",
)
@click.option(
    "--output",
    "output_path",
    type=click.Path(path_type=Path, dir_okay=False, writable=True),
    help="Output clean JSONL file",
)
@click.option(
    "--quarantine",
    "quarantine_path",
    type=click.Path(path_type=Path, dir_okay=False, writable=True),
    help="Optional quarantine JSONL file for rejected records",
)
def transform(
    input_path: Path,
    output_path: Optional[Path],
    quarantine_path: Optional[Path],
) -> None:
    """Transform and deduplicate a raw JSONL batch."""
    try:
        raw_records = read_jsonl(input_path)
    except (OSError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc

    result = TransformPipeline().transform_batch(raw_records, quarantine_path=quarantine_path)
    target_output = output_path or (get_data_dir("intermediate") / f"clean_{input_path.name}")
    write_jsonl(result.jobs, target_output)
    click.echo(
        f"Transformed {len(result.jobs)} jobs to {target_output} "
        f"(duplicates_removed={result.duplicates_removed}, quarantined={len(result.quarantined)})"
    )


@cli.command("load")
@click.option(
    "--input",
    "input_path",
    required=True,
    type=click.Path(path_type=Path, exists=True, dir_okay=False),
    help="Input clean JSONL file",
)
@click.option(
    "--target",
    type=click.Choice(["db", "csv", "parquet"], case_sensitive=False),
    default="db",
    show_default=True,
    help="Destination storage target",
)
@click.option("--db-url", default=None, help="Database URL (when --target db)")
@click.option(
    "--output",
    "output_path",
    type=click.Path(path_type=Path),
    help="Output path/directory (when --target csv or parquet)",
)
def load_cmd(
    input_path: Path,
    target: str,
    db_url: Optional[str],
    output_path: Optional[Path],
) -> None:
    """Load a clean JSONL batch into PostgreSQL/SQLite, CSV, or Parquet."""
    try:
        raw_records = read_jsonl(input_path)
        jobs = [JobListing.model_validate(item) for item in raw_records]
    except Exception as exc:
        raise click.ClickException(f"Failed to read job listings from {input_path}: {exc}") from exc

    target_lower = target.lower()
    try:
        if target_lower == "db":
            loader = DatabaseLoader(database_url=db_url)
            loader.init_schema()
            try:
                stats = loader.upsert_jobs(jobs)
            finally:
                loader.dispose()
            click.echo(
                f"Loaded {stats.total} jobs to database "
                f"(inserted={stats.inserted}, updated={stats.updated})"
            )
        elif target_lower == "csv":
            dest = output_path or (get_data_dir("processed") / f"{input_path.stem}.csv")
            saved = export_to_csv(jobs, dest)
            click.echo(f"Exported {len(jobs)} jobs to {saved}")
        else:
            dest_dir = output_path or (get_data_dir("processed") / "parquet")
            saved = export_to_parquet(jobs, dest_dir)
            click.echo(f"Exported {len(jobs)} jobs to {saved}")
    except JobScraperError as exc:
        raise click.ClickException(str(exc)) from exc


@cli.command()
@click.option("--db-url", default=None, help="Override database connection URL")
@click.option("--limit", type=click.IntRange(min=1), default=5, show_default=True)
def status(db_url: Optional[str], limit: int) -> None:
    """Show active job counts and recent pipeline run history."""
    loader = DatabaseLoader(database_url=db_url)
    loader.init_schema()
    try:
        active = loader.count_active_jobs()
        runs = loader.get_recent_runs(limit=limit)
    finally:
        loader.dispose()

    click.echo(f"Active jobs: {active}")
    if not runs:
        click.echo("No pipeline runs recorded yet.")
        return

    for run in runs:
        click.echo(
            f"{run.run_id} | {run.status:7s} | sites={','.join(run.scrapers_run)} "
            f"| extracted={run.jobs_extracted} | loaded={run.jobs_loaded} "
            f"| errors={run.errors_count}"
        )


def _default_raw_output_path(site: str, now: datetime) -> Path:
    date_part = now.strftime("%Y-%m-%d")
    timestamp = now.strftime("%Y%m%dT%H%M%S%fZ")
    return get_data_dir("raw") / f"site={site}" / f"dt={date_part}" / f"{site}_{timestamp}.jsonl"


def _write_jsonl_batch(
    jobs: List[JobListing],
    output: Path,
    *,
    site: str,
    pages: int,
    now: datetime,
) -> None:
    write_jsonl(jobs, output)
    manifest_path = output.with_suffix(".manifest.json")
    manifest = {
        "site": site,
        "scraped_at": now.isoformat(),
        "pages_requested": pages,
        "jobs_extracted": len(jobs),
        "output_file": output.name,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")


@cli.command()
@click.option("--all", "all_sites", is_flag=True, help="Scrape all enabled & registered sites")
@click.option("--site", default="drjobs", show_default=True, help="Site to scrape")
@click.option("--pages", type=click.IntRange(min=1), default=1, show_default=True)
@click.option(
    "--output",
    type=click.Path(path_type=Path, dir_okay=False, writable=True),
    help="JSONL output path (only valid for single-site scrape)",
)
def scrape(all_sites: bool, site: str, pages: int, output: Optional[Path]) -> None:
    """Scrape public job listings from one or all supported sites."""
    if all_sites:
        if output is not None:
            raise click.ClickException("--output cannot be combined with --all.")
        registered = set(list_registered_scrapers())
        target_sites = [name for name in get_enabled_sites() if name in registered]
        if not target_sites:
            raise click.ClickException("No enabled and registered sites are available to scrape.")
    else:
        target_sites = [site.strip().lower()]

    failures: list[str] = []
    for target_site in target_sites:
        now = datetime.now(timezone.utc)
        try:
            site_config = get_site_config(target_site)
            scraper = create_scraper(target_site, site_config=site_config)
            jobs = scraper.scrape(pages=pages)
        except (JobScraperError, ValueError) as exc:
            if not all_sites:
                raise click.ClickException(str(exc)) from exc
            failures.append(f"{target_site}: {exc}")
            continue

        if not jobs:
            msg = (
                f"No valid job listings were extracted for {target_site!r}. "
                "The page may have changed or returned no results."
            )
            if not all_sites:
                raise click.ClickException(msg)
            failures.append(msg)
            continue

        target_output = output if output is not None else _default_raw_output_path(target_site, now)
        try:
            _write_jsonl_batch(jobs, target_output, site=target_site, pages=pages, now=now)
        except OSError as exc:
            raise click.ClickException(
                f"Unable to write JSONL output to {target_output}: {exc}"
            ) from exc

        click.echo(f"Saved {len(jobs)} job listings for {target_site} to {target_output}")

    if failures:
        raise click.ClickException("Some sites failed: " + "; ".join(failures))


@cli.command()
@click.option("--host", default="127.0.0.1", show_default=True, help="Host interface to bind")
@click.option("--port", type=int, default=8000, show_default=True, help="Port to listen on")
@click.option("--reload", "reload_server", is_flag=True, help="Enable auto-reload for dev")
def web(host: str, port: int, reload_server: bool) -> None:
    """Start the FastAPI REST API and Web Dashboard server."""
    import uvicorn

    click.echo(f"Starting MENA Job Intelligence Web UI at http://{host}:{port}")
    uvicorn.run("api.app:app", host=host, port=port, reload=reload_server)


def main() -> None:
    """Entry point for setuptools console script."""
    from extract.utils.logger import init_logging_from_env

    init_logging_from_env()
    cli()


if __name__ == "__main__":
    main()
