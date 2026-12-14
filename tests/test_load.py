"""Unit and integration tests for the load layer (SQLAlchemy, CSV, Parquet)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import importlib.util

import pandas as pd
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from core.exceptions import LoadError
from core.models import Currency, ExperienceRequirement, JobListing, PipelineRun, SalaryInfo
from load import (
    CompanyRecord,
    DatabaseLoader,
    JobRecord,
    JobSkillRecord,
    export_to_csv,
    export_to_parquet,
)


def _sample_job(
    job_id: str = "drjobs_100",
    *,
    company: str = "MENA Data Co",
    title: str = "Senior Data Engineer",
    skills: list[str] | None = None,
    scraped_at: datetime | None = None,
) -> JobListing:
    ts = scraped_at or datetime.now(timezone.utc)
    return JobListing(
        job_id=job_id,
        source="drjobs",
        source_url=f"https://drjobs.ae/jobs/{job_id}",
        content_hash="a" * 64,
        title=title,
        company=company,
        location="Dubai - UAE",
        country="AE",
        city="Dubai",
        work_arrangement="Remote",
        salary=SalaryInfo(
            min_amount=18000,
            max_amount=24000,
            currency=Currency.AED,
            period="monthly",
        ),
        salary_min=18000,
        salary_max=24000,
        currency=Currency.AED,
        description="Build Python and SQL pipelines on AWS.",
        skills=skills if skills is not None else ["Python", "SQL", "AWS"],
        languages=["en"],
        experience=ExperienceRequirement(min_years=5),
        scraped_at=ts,
        first_seen_at=ts,
        last_seen_at=ts,
    )


def test_database_loader_idempotent_upserts_and_company_dedup(tmp_path):
    db_url = f"sqlite:///{(tmp_path / 'test_jobs.db').as_posix()}"
    loader = DatabaseLoader(db_url)
    loader.init_schema()

    t1 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    t2 = t1 + timedelta(days=1)

    job1 = _sample_job("drjobs_1", company="MENA Data Co", scraped_at=t1)
    job2 = _sample_job("drjobs_2", company="  mena   data co ", scraped_at=t1)

    stats1 = loader.upsert_jobs([job1, job2])
    assert stats1.inserted == 2
    assert stats1.updated == 0
    assert loader.count_active_jobs("drjobs") == 2

    # Re-upsert job1 with updated title & skills at t2
    job1_updated = _sample_job(
        "drjobs_1",
        company="MENA Data Co",
        title="Staff Data Engineer",
        skills=["Python", "dbt"],
        scraped_at=t2,
    )
    stats2 = loader.upsert_jobs([job1_updated])
    assert stats2.inserted == 0
    assert stats2.updated == 1
    assert loader.count_active_jobs("drjobs") == 2

    with Session(loader.engine) as session:
        company_count = session.scalar(select(func.count(CompanyRecord.id)))
        assert company_count == 1

        stored = session.get(JobRecord, "drjobs_1")
        assert stored is not None
        assert stored.title == "Staff Data Engineer"
        # SQLite strips tzinfo; compare naive UTC timestamps
        assert stored.first_seen_at.replace(tzinfo=None) == t1.replace(tzinfo=None)
        assert stored.last_seen_at.replace(tzinfo=None) == t2.replace(tzinfo=None)

        stored_skills = sorted(
            session.scalars(select(JobSkillRecord.skill).where(JobSkillRecord.job_id == "drjobs_1"))
        )
        assert stored_skills == ["Python", "dbt"]

    # Mark drjobs_2 inactive when only drjobs_1 is seen
    deactivated = loader.mark_stale_jobs_inactive("drjobs", active_job_ids=["drjobs_1"])
    assert deactivated == 1
    assert loader.count_active_jobs("drjobs") == 1

    loader.dispose()


def test_database_loader_records_and_reads_pipeline_runs(tmp_path):
    db_url = f"sqlite:///{(tmp_path / 'runs.db').as_posix()}"
    loader = DatabaseLoader(db_url)
    loader.init_schema()

    run = PipelineRun(
        run_id="run_20261215_001",
        status="success",
        scrapers_run=["drjobs"],
        jobs_extracted=25,
        jobs_transformed=24,
        jobs_loaded=24,
    )
    loader.record_pipeline_run(run)

    recent = loader.get_recent_runs(limit=5)
    assert len(recent) == 1
    assert recent[0].run_id == "run_20261215_001"
    assert recent[0].jobs_loaded == 24
    assert recent[0].status == "success"

    loader.dispose()


def test_export_to_csv_and_parquet(tmp_path):
    jobs = [_sample_job("drjobs_csv_1")]

    csv_path = export_to_csv(jobs, tmp_path / "exports" / "jobs.csv")
    assert csv_path.exists()
    df = pd.read_csv(csv_path)
    assert len(df) == 1
    assert df.loc[0, "job_id"] == "drjobs_csv_1"
    assert df.loc[0, "skills"] == "Python|SQL|AWS"

    has_pyarrow = importlib.util.find_spec("pyarrow") is not None
    if has_pyarrow:
        pq_path = export_to_parquet(jobs, tmp_path / "parquet", partition_date="2026-12-15")
        assert pq_path.exists()
        assert "dt=2026-12-15" in str(pq_path)
    else:
        with pytest.raises(LoadError, match="pyarrow"):
            export_to_parquet(jobs, tmp_path / "parquet", partition_date="2026-12-15")
