"""End-to-end tests for PipelineRunner and CLI ETL commands."""

from __future__ import annotations

from click.testing import CliRunner

from core.exceptions import ScraperError
from core.models import JobListing
import job_scraper.cli as cli_module
from load.database import DatabaseLoader
from pipeline.runner import PipelineRunner, write_jsonl


class _FakeScraper:
    def __init__(self, jobs=None, error=None):
        self._jobs = jobs or []
        self._error = error

    def scrape(self, pages=1):
        if self._error is not None:
            raise self._error
        return self._jobs


def _make_raw_job(job_id: str, source: str = "drjobs") -> JobListing:
    return JobListing(
        job_id=job_id,
        source=source,
        source_url=f"https://drjobs.ae/jobs/{job_id}",
        title="Senior Data Engineer",
        company="Gulf Analytics",
        location="Dubai - UAE",
        description=(
            "Remote position. Requires 5+ years Python, SQL, and Apache Airflow. "
            "Salary 20,000 - 25,000 AED monthly."
        ),
    )


def test_pipeline_runner_full_etl_and_csv_export(tmp_path):
    db_url = f"sqlite:///{(tmp_path / 'etl.db').as_posix()}"
    loader = DatabaseLoader(db_url)
    raw_job = _make_raw_job("drjobs_pipe_1")

    runner = PipelineRunner(
        db_loader=loader,
        data_dir=tmp_path / "data",
        scraper_factory=lambda site, site_config=None: _FakeScraper([raw_job]),
        site_config_getter=lambda site: {"enabled": True},
    )

    report = runner.run(sites=["drjobs"], pages=1, export_csv=True)

    assert report.run.status == "success"
    assert report.run.jobs_extracted == 1
    assert report.run.jobs_transformed == 1
    assert report.run.jobs_loaded == 1
    assert report.csv_path is not None and report.csv_path.exists()
    assert loader.count_active_jobs("drjobs") == 1
    assert len(loader.get_recent_runs(limit=5)) == 1
    loader.dispose()


def test_pipeline_runner_isolates_per_site_failure(tmp_path):
    db_url = f"sqlite:///{(tmp_path / 'partial.db').as_posix()}"
    loader = DatabaseLoader(db_url)
    good_job = _make_raw_job("drjobs_ok_1", source="drjobs")

    def fake_factory(site, site_config=None):
        if site == "broken_site":
            return _FakeScraper(error=ScraperError("403 Forbidden"))
        return _FakeScraper([good_job])

    runner = PipelineRunner(
        db_loader=loader,
        data_dir=tmp_path / "data",
        scraper_factory=fake_factory,
        site_config_getter=lambda site: {"enabled": True},
    )

    report = runner.run(sites=["drjobs", "broken_site"], pages=1)

    assert report.run.status == "partial"
    assert report.run.jobs_loaded == 1
    assert report.run.errors_count == 1
    assert any("broken_site" in err for err in report.run.errors)
    loader.dispose()


def test_pipeline_runner_dry_run_writes_nothing(tmp_path):
    raw_job = _make_raw_job("drjobs_dry_1")
    data_dir = tmp_path / "data"

    runner = PipelineRunner(
        data_dir=data_dir,
        scraper_factory=lambda site, site_config=None: _FakeScraper([raw_job]),
        site_config_getter=lambda site: {"enabled": True},
    )

    report = runner.run(sites=["drjobs"], dry_run=True)

    assert report.run.status == "success"
    assert report.run.jobs_transformed == 1
    assert report.run.jobs_loaded == 0
    assert not data_dir.exists()


def test_cli_transform_load_and_status_workflow(tmp_path):
    raw_file = tmp_path / "raw.jsonl"
    clean_file = tmp_path / "clean.jsonl"
    csv_file = tmp_path / "jobs.csv"
    db_url = f"sqlite:///{(tmp_path / 'cli_etl.db').as_posix()}"

    write_jsonl([_make_raw_job("drjobs_cli_1")], raw_file)

    runner = CliRunner()

    t_res = runner.invoke(
        cli_module.cli,
        ["transform", "--input", str(raw_file), "--output", str(clean_file)],
    )
    assert t_res.exit_code == 0, t_res.output
    assert clean_file.exists()

    l_db = runner.invoke(
        cli_module.cli,
        ["load", "--input", str(clean_file), "--target", "db", "--db-url", db_url],
    )
    assert l_db.exit_code == 0, l_db.output
    assert "inserted=1" in l_db.output

    l_csv = runner.invoke(
        cli_module.cli,
        ["load", "--input", str(clean_file), "--target", "csv", "--output", str(csv_file)],
    )
    assert l_csv.exit_code == 0, l_csv.output
    assert csv_file.exists()

    s_res = runner.invoke(cli_module.cli, ["status", "--db-url", db_url])
    assert s_res.exit_code == 0, s_res.output
    assert "Active jobs: 1" in s_res.output
