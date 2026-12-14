"""Optional sample MENA dataset seeder for hosted portfolio demos (JOB_SCRAPER_SEED_DEMO=true)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from pydantic import HttpUrl, TypeAdapter

from core.models import JobListing, PipelineRun
from load.database import DatabaseLoader
from transform.pipeline import TransformPipeline

_URL_ADAPTER = TypeAdapter(HttpUrl)


def _url(raw: str) -> HttpUrl:
    return _URL_ADAPTER.validate_python(raw)


def seed_demo_data_if_empty(loader: DatabaseLoader) -> int:
    """Populate realistic sample MENA Data Engineering jobs when the DB has 0 jobs."""
    if loader.count_active_jobs() > 0:
        return 0

    now = datetime.now(timezone.utc)
    raw_samples = [
        JobListing(
            job_id="drjobs_demo_001",
            source="drjobs",
            source_url=_url("https://www.drjobs.ae/jobs/senior-data-engineer-dubai-demo001"),
            title="Senior Data Engineer",
            company="Emirates Cloud Analytics",
            location="Dubai - UAE",
            description=(
                "Hybrid role in Dubai. Build scalable Python, SQL, Apache Airflow, dbt, and "
                "Snowflake data pipelines on AWS with Docker and Terraform. "
                "Requires 5+ years experience. Salary 22,000 - 30,000 AED monthly."
            ),
            posted_date=now - timedelta(days=1),
            scraped_at=now,
        ),
        JobListing(
            job_id="drjobs_demo_002",
            source="drjobs",
            source_url=_url("https://www.drjobs.ae/jobs/analytics-engineer-riyadh-demo002"),
            title="Lead Analytics Engineer",
            company="Riyadh FinTech Group",
            location="Riyadh, Saudi Arabia",
            description=(
                "Remote friendly. Own PostgreSQL, dbt, BigQuery, and Power BI models. "
                "Requires 6-9 years experience. Salary 26,000 - 34,000 SAR monthly."
            ),
            posted_date=now - timedelta(days=2),
            scraped_at=now,
        ),
        JobListing(
            job_id="drjobs_demo_003",
            source="drjobs",
            source_url=_url("https://www.drjobs.ae/jobs/data-platform-engineer-cairo-demo003"),
            title="Mid-Level Data Platform Engineer",
            company="Nile Data Labs",
            location="القاهرة، مصر",
            description=(
                "عمل عن بعد. تطوير خطوط بيانات باستخدام Python, PySpark, Apache Kafka, "
                "PostgreSQL, Docker, و CI/CD. خبرة 3 إلى 5 سنوات. "
                "الراتب من 35000 إلى 50000 جنيه شهرياً."
            ),
            posted_date=now - timedelta(days=3),
            scraped_at=now,
        ),
        JobListing(
            job_id="drjobs_demo_004",
            source="drjobs",
            source_url=_url("https://www.drjobs.ae/jobs/junior-data-engineer-doha-demo004"),
            title="Junior Data Engineer",
            company="Doha Digital Ventures",
            location="Doha, Qatar",
            description=(
                "On-site role in Doha. Build ETL pipelines using Python, SQL, Pandas, and Azure. "
                "Requires 1-2 years experience. Salary 12,000 - 16,000 QAR monthly."
            ),
            posted_date=now - timedelta(days=2),
            scraped_at=now,
        ),
        JobListing(
            job_id="drjobs_demo_005",
            source="drjobs",
            source_url=_url("https://www.drjobs.ae/jobs/streaming-engineer-abudhabi-demo005"),
            title="Senior Streaming Data Engineer",
            company="Abu Dhabi Mobility AI",
            location="Abu Dhabi - UAE",
            description=(
                "Remote option available. Real-time ingestion with Apache Kafka, Apache Spark, "
                "ClickHouse, Python, and Kubernetes on GCP. 5+ years experience. "
                "Salary 25,000 - 33,000 AED monthly."
            ),
            posted_date=now - timedelta(hours=12),
            scraped_at=now,
        ),
    ]

    result = TransformPipeline().transform_batch(raw_samples)
    stats = loader.upsert_jobs(result.jobs)
    loader.record_pipeline_run(
        PipelineRun(
            run_id="demo_seed_initial",
            start_time=now,
            end_time=now,
            status="success",
            scrapers_run=["drjobs"],
            jobs_extracted=len(raw_samples),
            jobs_transformed=len(result.jobs),
            jobs_loaded=stats.total,
        )
    )
    return stats.total
