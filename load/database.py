"""SQLAlchemy 2.0 database loader with idempotent upserts and run-history tracking."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import logging
from pathlib import Path
from typing import Iterable, List, Optional, Sequence

from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from core.config import get_app_config
from core.exceptions import LoadError
from core.models import JobListing, PipelineRun
from load.orm import Base, CompanyRecord, JobRecord, JobSkillRecord, PipelineRunRecord

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LoadStats:
    """Summary counts from a database upsert batch."""

    inserted: int = 0
    updated: int = 0

    @property
    def total(self) -> int:
        return self.inserted + self.updated


def resolve_database_url(database_url: Optional[str] = None) -> str:
    """Resolve database connection URL from argument, AppConfig, or local SQLite default."""
    if database_url:
        return database_url

    app_cfg = get_app_config()
    if app_cfg.database_url:
        return app_cfg.database_url

    db_path = app_cfg.db_path or (app_cfg.data_dir / "jobs.db")
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{Path(db_path).as_posix()}"


def _normalize_company_key(name: str) -> str:
    return " ".join(name.lower().split())


class DatabaseLoader:
    """Repository for idempotently loading JobListing records into PostgreSQL or SQLite."""

    def __init__(self, database_url: Optional[str] = None, *, echo: bool = False) -> None:
        self.database_url = resolve_database_url(database_url)
        self.engine: Engine = create_engine(
            self.database_url,
            echo=echo,
            future=True,
            pool_pre_ping=True,
        )
        self._session_factory = sessionmaker(bind=self.engine, expire_on_commit=False)

    def init_schema(self) -> None:
        """Create tables if they do not exist (dev/tests; production uses Alembic)."""
        Base.metadata.create_all(self.engine)

    def upsert_jobs(self, jobs: Sequence[JobListing]) -> LoadStats:
        """Idempotently insert or update a batch of JobListing records."""
        if not jobs:
            return LoadStats()

        inserted = 0
        updated = 0

        try:
            with self._session_factory() as session:
                company_cache: dict[str, CompanyRecord] = {}

                for job in jobs:
                    company_rec = self._get_or_create_company(session, job.company, company_cache)
                    existing = session.get(JobRecord, job.job_id)

                    now = job.scraped_at or datetime.now(timezone.utc)
                    first_seen = job.first_seen_at or now
                    last_seen = job.last_seen_at or now

                    salary_period = job.salary.period if job.salary is not None else None
                    is_negotiable = job.salary.is_negotiable if job.salary is not None else False
                    exp_min = job.experience.min_years if job.experience is not None else None
                    exp_max = job.experience.max_years if job.experience is not None else None

                    if existing is None:
                        record = JobRecord(
                            job_id=job.job_id,
                            source=job.source,
                            source_url=str(job.source_url),
                            content_hash=job.content_hash,
                            company_id=company_rec.id,
                            company_name=job.company,
                            title=job.title,
                            location=job.location,
                            country=job.country,
                            city=job.city,
                            job_type=str(job.job_type) if job.job_type is not None else None,
                            seniority=str(job.seniority) if job.seniority is not None else None,
                            work_arrangement=job.work_arrangement,
                            salary_min=job.salary_min,
                            salary_max=job.salary_max,
                            currency=str(job.currency) if job.currency is not None else None,
                            salary_period=salary_period,
                            is_negotiable=is_negotiable,
                            description=job.description,
                            requirements=job.requirements,
                            languages=list(job.languages),
                            experience_min_years=exp_min,
                            experience_max_years=exp_max,
                            posted_date=job.posted_date,
                            scraped_at=now,
                            first_seen_at=first_seen,
                            last_seen_at=last_seen,
                            expiry_date=job.expiry_date,
                            is_active=job.is_active,
                            is_remote=bool(job.is_remote),
                            has_salary_info=job.has_salary_info,
                        )
                        record.skills_rel = [
                            JobSkillRecord(job_id=job.job_id, skill=skill) for skill in job.skills
                        ]
                        session.add(record)
                        inserted += 1
                    else:
                        existing.source_url = str(job.source_url)
                        existing.content_hash = job.content_hash
                        existing.company_id = company_rec.id
                        existing.company_name = job.company
                        existing.title = job.title
                        existing.location = job.location
                        existing.country = job.country
                        existing.city = job.city
                        existing.job_type = str(job.job_type) if job.job_type is not None else None
                        existing.seniority = (
                            str(job.seniority) if job.seniority is not None else None
                        )
                        existing.work_arrangement = job.work_arrangement
                        existing.salary_min = job.salary_min
                        existing.salary_max = job.salary_max
                        existing.currency = str(job.currency) if job.currency is not None else None
                        existing.salary_period = salary_period
                        existing.is_negotiable = is_negotiable
                        existing.description = job.description
                        existing.requirements = job.requirements
                        existing.languages = list(job.languages)
                        existing.experience_min_years = exp_min
                        existing.experience_max_years = exp_max
                        existing.posted_date = job.posted_date or existing.posted_date
                        existing.scraped_at = now
                        existing.last_seen_at = last_seen
                        existing.expiry_date = job.expiry_date
                        existing.is_active = True
                        existing.is_remote = bool(job.is_remote)
                        existing.has_salary_info = job.has_salary_info
                        existing.skills_rel.clear()
                        session.flush()
                        existing.skills_rel.extend(
                            JobSkillRecord(job_id=job.job_id, skill=skill) for skill in job.skills
                        )
                        updated += 1

                session.commit()
        except SQLAlchemyError as exc:
            raise LoadError(f"Failed to upsert jobs into database: {exc}") from exc

        logger.info(
            "Upserted %s job(s) (inserted=%s, updated=%s)",
            inserted + updated,
            inserted,
            updated,
        )
        return LoadStats(inserted=inserted, updated=updated)

    def mark_stale_jobs_inactive(
        self,
        source: str,
        active_job_ids: Iterable[str],
        *,
        seen_before: Optional[datetime] = None,
    ) -> int:
        """Mark active jobs from `source` not present in `active_job_ids` as inactive."""
        active_set = set(active_job_ids)
        try:
            with self._session_factory() as session:
                stmt = select(JobRecord).where(
                    JobRecord.source == source,
                    JobRecord.is_active.is_(True),
                )
                if seen_before is not None:
                    stmt = stmt.where(JobRecord.last_seen_at < seen_before)

                deactivated = 0
                for record in session.scalars(stmt):
                    if record.job_id not in active_set:
                        record.is_active = False
                        deactivated += 1
                session.commit()
                return deactivated
        except SQLAlchemyError as exc:
            raise LoadError(f"Failed to mark stale jobs inactive: {exc}") from exc

    def record_pipeline_run(self, run: PipelineRun) -> None:
        """Insert or update a PipelineRun audit record."""
        try:
            with self._session_factory() as session:
                record = PipelineRunRecord(
                    run_id=run.run_id,
                    start_time=run.start_time,
                    end_time=run.end_time,
                    status=run.status,
                    scrapers_run=list(run.scrapers_run),
                    jobs_extracted=run.jobs_extracted,
                    jobs_transformed=run.jobs_transformed,
                    jobs_loaded=run.jobs_loaded,
                    errors_count=run.errors_count,
                    errors=list(run.errors),
                    warnings=list(run.warnings),
                )
                session.merge(record)
                session.commit()
        except SQLAlchemyError as exc:
            raise LoadError(f"Failed to record pipeline run {run.run_id}: {exc}") from exc

    def get_recent_runs(self, limit: int = 10) -> List[PipelineRun]:
        """Fetch recent PipelineRun records ordered newest first."""
        with self._session_factory() as session:
            stmt = (
                select(PipelineRunRecord)
                .order_by(PipelineRunRecord.start_time.desc())
                .limit(limit)
            )
            records = list(session.scalars(stmt))
            return [
                PipelineRun(
                    run_id=r.run_id,
                    start_time=r.start_time,
                    end_time=r.end_time,
                    status=r.status,
                    scrapers_run=list(r.scrapers_run or []),
                    jobs_extracted=r.jobs_extracted,
                    jobs_transformed=r.jobs_transformed,
                    jobs_loaded=r.jobs_loaded,
                    errors_count=r.errors_count,
                    errors=list(r.errors or []),
                    warnings=list(r.warnings or []),
                )
                for r in records
            ]

    def count_active_jobs(self, source: Optional[str] = None) -> int:
        """Return count of active jobs, optionally filtered by source."""
        with self._session_factory() as session:
            stmt = select(func.count(JobRecord.job_id)).where(JobRecord.is_active.is_(True))
            if source is not None:
                stmt = stmt.where(JobRecord.source == source)
            return int(session.scalar(stmt) or 0)

    def dispose(self) -> None:
        """Dispose underlying SQLAlchemy engine."""
        self.engine.dispose()

    def _get_or_create_company(
        self,
        session: Session,
        name: str,
        cache: dict[str, CompanyRecord],
    ) -> CompanyRecord:
        norm = _normalize_company_key(name)
        if norm in cache:
            return cache[norm]

        existing = session.scalar(
            select(CompanyRecord).where(CompanyRecord.normalized_name == norm)
        )
        if existing is not None:
            cache[norm] = existing
            return existing

        company = CompanyRecord(name=name, normalized_name=norm)
        session.add(company)
        session.flush()
        cache[norm] = company
        return company
