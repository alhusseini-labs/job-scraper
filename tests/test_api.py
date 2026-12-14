"""Integration tests for the FastAPI REST API and built-in Web Dashboard."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient

from api.app import create_app
from core.models import Currency, JobListing, SalaryInfo, SeniorityLevel
from load.database import DatabaseLoader
from pipeline.runner import PipelineRunner


def _seed_db(db_url: str) -> None:
    loader = DatabaseLoader(db_url)
    loader.init_schema()
    now = datetime.now(timezone.utc)
    jobs = [
        JobListing(
            job_id="drjobs_web_1",
            source="drjobs",
            source_url="https://drjobs.ae/jobs/1",
            title="Senior Data Engineer",
            company="Dubai Cloud",
            location="Dubai - UAE",
            country="AE",
            city="Dubai",
            seniority=SeniorityLevel.SENIOR,
            work_arrangement="Remote",
            salary=SalaryInfo(
                min_amount=20000,
                max_amount=28000,
                currency=Currency.AED,
                period="monthly",
            ),
            salary_min=20000,
            salary_max=28000,
            currency=Currency.AED,
            description="Build Python, Apache Airflow, and dbt pipelines.",
            skills=["Python", "Apache Airflow", "dbt"],
            languages=["en"],
            scraped_at=now,
            first_seen_at=now,
            last_seen_at=now,
        ),
        JobListing(
            job_id="drjobs_web_2",
            source="drjobs",
            source_url="https://drjobs.ae/jobs/2",
            title="Junior Analytics Engineer",
            company="Cairo Data",
            location="Cairo, Egypt",
            country="EG",
            city="Cairo",
            seniority=SeniorityLevel.JUNIOR,
            work_arrangement="On-site",
            description="Write SQL and Power BI dashboards.",
            skills=["SQL", "Power BI"],
            languages=["en"],
            scraped_at=now,
            first_seen_at=now,
            last_seen_at=now,
        ),
    ]
    loader.upsert_jobs(jobs)
    loader.dispose()


def test_dashboard_and_explorer_analytics_endpoints(tmp_path):
    db_url = f"sqlite:///{(tmp_path / 'web.db').as_posix()}"
    _seed_db(db_url)
    client = TestClient(create_app(database_url=db_url))

    home = client.get("/")
    assert home.status_code == 200
    assert "MENA Job Intelligence" in home.text

    health = client.get("/api/health").json()
    assert health["status"] == "ok"
    assert health["active_jobs"] == 2

    all_jobs = client.get("/api/jobs").json()
    assert all_jobs["total"] == 2

    filtered = client.get("/api/jobs", params={"country": "AE", "skill": "dbt", "remote": "true"})
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["job_id"] == "drjobs_web_1"

    detail = client.get("/api/jobs/drjobs_web_1")
    assert detail.status_code == 200
    assert "Apache Airflow" in detail.json()["description"]

    assert client.get("/api/jobs/unknown_id").status_code == 404

    analytics = client.get("/api/analytics").json()
    assert analytics["active_jobs"] == 2
    assert analytics["remote_jobs"] == 1
    assert analytics["jobs_with_salary"] == 1
    assert analytics["salary_by_currency"][0]["currency"] == "AED"

    sites = client.get("/api/sites").json()
    assert any(s["name"] == "drjobs" and s["registered"] is True for s in sites)


def test_pipeline_trigger_endpoint_executes_and_records_run(tmp_path):
    db_url = f"sqlite:///{(tmp_path / 'trigger.db').as_posix()}"
    loader = DatabaseLoader(db_url)
    loader.init_schema()

    class _StubScraper:
        def scrape(self, pages=1):
            return [
                JobListing(
                    job_id="drjobs_bg_1",
                    source="drjobs",
                    source_url="https://drjobs.ae/jobs/bg1",
                    title="Data Platform Engineer",
                    company="Gulf Tech",
                    location="Riyadh, Saudi Arabia",
                    description="Python and Kafka pipelines.",
                )
            ]

    def runner_factory():
        return PipelineRunner(
            db_loader=loader,
            data_dir=tmp_path / "data",
            scraper_factory=lambda site, site_config=None: _StubScraper(),
            site_config_getter=lambda site: {"enabled": True},
        )

    client = TestClient(create_app(database_url=db_url, runner_factory=runner_factory))
    resp = client.post("/api/pipeline/run", json={"sites": ["drjobs"], "pages": 1})
    assert resp.status_code == 202
    assert resp.json()["accepted"] is True

    runs = client.get("/api/runs").json()
    assert len(runs) == 1
    assert runs[0]["status"] == "success"
    assert runs[0]["jobs_loaded"] == 1
    loader.dispose()


def test_demo_seed_populates_empty_db_when_enabled(monkeypatch, tmp_path):
    monkeypatch.setenv("JOB_SCRAPER_SEED_DEMO", "true")
    db_url = f"sqlite:///{(tmp_path / 'demo.db').as_posix()}"

    client = TestClient(create_app(database_url=db_url))
    analytics = client.get("/api/analytics").json()
    assert analytics["active_jobs"] == 5
    assert analytics["jobs_with_salary"] == 5
    assert len(analytics["top_skills"]) > 0
