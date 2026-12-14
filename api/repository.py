"""Read/query repository powering the FastAPI Explorer & Analytics endpoints."""

from __future__ import annotations

from typing import List, Optional, Tuple

from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session, selectinload

from api.schemas import (
    AnalyticsResponse,
    CountBucket,
    JobDetailResponse,
    JobSummaryResponse,
    PipelineRunResponse,
    SalaryCurrencyStats,
)
from load.database import DatabaseLoader
from load.orm import CompanyRecord, JobRecord, JobSkillRecord


def _to_summary(rec: JobRecord) -> JobSummaryResponse:
    return JobSummaryResponse(
        job_id=rec.job_id,
        source=rec.source,
        source_url=rec.source_url,
        title=rec.title,
        company=rec.company_name,
        location=rec.location,
        country=rec.country,
        city=rec.city,
        job_type=rec.job_type,
        seniority=rec.seniority,
        work_arrangement=rec.work_arrangement,
        salary_min=rec.salary_min,
        salary_max=rec.salary_max,
        currency=rec.currency,
        salary_period=rec.salary_period,
        skills=sorted(s.skill for s in rec.skills_rel),
        languages=list(rec.languages or []),
        posted_date=rec.posted_date,
        scraped_at=rec.scraped_at,
        is_active=rec.is_active,
        is_remote=rec.is_remote,
        has_salary_info=rec.has_salary_info,
    )


def _to_detail(rec: JobRecord) -> JobDetailResponse:
    summary = _to_summary(rec)
    return JobDetailResponse(
        **summary.model_dump(),
        description=rec.description,
        requirements=rec.requirements,
        experience_min_years=rec.experience_min_years,
        experience_max_years=rec.experience_max_years,
        first_seen_at=rec.first_seen_at,
        last_seen_at=rec.last_seen_at,
    )


class JobQueryRepository:
    """Query layer on top of DatabaseLoader for web search and analytics."""

    def __init__(self, loader: DatabaseLoader) -> None:
        self.loader = loader

    def search_jobs(
        self,
        *,
        q: Optional[str] = None,
        country: Optional[str] = None,
        city: Optional[str] = None,
        seniority: Optional[str] = None,
        is_remote: Optional[bool] = None,
        skill: Optional[str] = None,
        source: Optional[str] = None,
        active_only: bool = True,
        limit: int = 24,
        offset: int = 0,
    ) -> Tuple[List[JobSummaryResponse], int]:
        with Session(self.loader.engine) as session:
            stmt = select(JobRecord).options(selectinload(JobRecord.skills_rel))
            count_stmt = select(func.count(func.distinct(JobRecord.job_id)))

            if active_only:
                stmt = stmt.where(JobRecord.is_active.is_(True))
                count_stmt = count_stmt.where(JobRecord.is_active.is_(True))
            if q:
                like_q = f"%{q.strip()}%"
                cond = or_(
                    JobRecord.title.ilike(like_q),
                    JobRecord.company_name.ilike(like_q),
                    JobRecord.description.ilike(like_q),
                    JobRecord.location.ilike(like_q),
                )
                stmt = stmt.where(cond)
                count_stmt = count_stmt.where(cond)
            if country:
                stmt = stmt.where(JobRecord.country == country.upper())
                count_stmt = count_stmt.where(JobRecord.country == country.upper())
            if city:
                stmt = stmt.where(JobRecord.city.ilike(f"%{city.strip()}%"))
                count_stmt = count_stmt.where(JobRecord.city.ilike(f"%{city.strip()}%"))
            if seniority:
                stmt = stmt.where(JobRecord.seniority == seniority.lower())
                count_stmt = count_stmt.where(JobRecord.seniority == seniority.lower())
            if is_remote is not None:
                stmt = stmt.where(JobRecord.is_remote.is_(is_remote))
                count_stmt = count_stmt.where(JobRecord.is_remote.is_(is_remote))
            if source:
                stmt = stmt.where(JobRecord.source == source.lower())
                count_stmt = count_stmt.where(JobRecord.source == source.lower())
            if skill:
                stmt = stmt.join(JobSkillRecord).where(
                    func.lower(JobSkillRecord.skill) == skill.strip().lower()
                )
                count_stmt = count_stmt.join(JobSkillRecord).where(
                    func.lower(JobSkillRecord.skill) == skill.strip().lower()
                )

            total = int(session.scalar(count_stmt) or 0)
            stmt = stmt.order_by(desc(JobRecord.scraped_at)).limit(limit).offset(offset)
            records = list(session.scalars(stmt).unique())
            return [_to_summary(rec) for rec in records], total

    def get_job(self, job_id: str) -> Optional[JobDetailResponse]:
        with Session(self.loader.engine) as session:
            stmt = (
                select(JobRecord)
                .options(selectinload(JobRecord.skills_rel))
                .where(JobRecord.job_id == job_id)
            )
            record = session.scalar(stmt)
            return _to_detail(record) if record is not None else None

    def get_analytics(self) -> AnalyticsResponse:
        with Session(self.loader.engine) as session:
            total_jobs = int(session.scalar(select(func.count(JobRecord.job_id))) or 0)
            active_jobs = int(
                session.scalar(
                    select(func.count(JobRecord.job_id)).where(JobRecord.is_active.is_(True))
                )
                or 0
            )
            remote_jobs = int(
                session.scalar(
                    select(func.count(JobRecord.job_id)).where(
                        JobRecord.is_active.is_(True),
                        JobRecord.is_remote.is_(True),
                    )
                )
                or 0
            )
            jobs_with_salary = int(
                session.scalar(
                    select(func.count(JobRecord.job_id)).where(
                        JobRecord.is_active.is_(True),
                        JobRecord.has_salary_info.is_(True),
                    )
                )
                or 0
            )
            total_companies = int(session.scalar(select(func.count(CompanyRecord.id))) or 0)

            skill_rows = session.execute(
                select(JobSkillRecord.skill, func.count(JobSkillRecord.job_id).label("cnt"))
                .join(JobRecord, JobRecord.job_id == JobSkillRecord.job_id)
                .where(JobRecord.is_active.is_(True))
                .group_by(JobSkillRecord.skill)
                .order_by(desc("cnt"))
                .limit(12)
            ).all()

            country_rows = session.execute(
                select(JobRecord.country, func.count(JobRecord.job_id).label("cnt"))
                .where(JobRecord.is_active.is_(True), JobRecord.country.is_not(None))
                .group_by(JobRecord.country)
                .order_by(desc("cnt"))
                .limit(10)
            ).all()

            seniority_rows = session.execute(
                select(JobRecord.seniority, func.count(JobRecord.job_id).label("cnt"))
                .where(JobRecord.is_active.is_(True), JobRecord.seniority.is_not(None))
                .group_by(JobRecord.seniority)
                .order_by(desc("cnt"))
            ).all()

            company_rows = session.execute(
                select(JobRecord.company_name, func.count(JobRecord.job_id).label("cnt"))
                .where(JobRecord.is_active.is_(True))
                .group_by(JobRecord.company_name)
                .order_by(desc("cnt"))
                .limit(10)
            ).all()

            salary_rows = session.execute(
                select(
                    JobRecord.currency,
                    func.count(JobRecord.job_id).label("cnt"),
                    func.avg(JobRecord.salary_min),
                    func.avg(JobRecord.salary_max),
                )
                .where(
                    JobRecord.is_active.is_(True),
                    JobRecord.has_salary_info.is_(True),
                    JobRecord.currency.is_not(None),
                )
                .group_by(JobRecord.currency)
                .order_by(desc("cnt"))
            ).all()

            return AnalyticsResponse(
                total_jobs=total_jobs,
                active_jobs=active_jobs,
                remote_jobs=remote_jobs,
                jobs_with_salary=jobs_with_salary,
                total_companies=total_companies,
                top_skills=[CountBucket(name=str(r[0]), count=int(r[1])) for r in skill_rows],
                by_country=[CountBucket(name=str(r[0]), count=int(r[1])) for r in country_rows],
                by_seniority=[CountBucket(name=str(r[0]), count=int(r[1])) for r in seniority_rows],
                top_companies=[CountBucket(name=str(r[0]), count=int(r[1])) for r in company_rows],
                salary_by_currency=[
                    SalaryCurrencyStats(
                        currency=str(r[0]),
                        count=int(r[1]),
                        avg_min=round(float(r[2]), 1) if r[2] is not None else None,
                        avg_max=round(float(r[3]), 1) if r[3] is not None else None,
                    )
                    for r in salary_rows
                ],
            )

    def get_recent_runs(self, limit: int = 20) -> List[PipelineRunResponse]:
        runs = self.loader.get_recent_runs(limit=limit)
        return [PipelineRunResponse(**r.model_dump()) for r in runs]
