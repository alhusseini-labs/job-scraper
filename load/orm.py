"""SQLAlchemy 2.0 ORM models compatible with PostgreSQL 16 and SQLite."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, List, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Declarative base for all job-scraper relational tables."""


class CompanyRecord(Base):
    """Deduplicated company dimension table."""

    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    normalized_name: Mapped[str] = mapped_column(
        String(200), nullable=False, unique=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )

    jobs: Mapped[List["JobRecord"]] = relationship(back_populates="company_ref")


class JobRecord(Base):
    """Normalized job listing table with lifecycle tracking."""

    __tablename__ = "jobs"
    __table_args__ = (
        Index("ix_jobs_source_active", "source", "is_active"),
        Index("ix_jobs_country_city", "country", "city"),
    )

    job_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    content_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)

    company_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("companies.id", ondelete="SET NULL"), nullable=True, index=True
    )
    company_name: Mapped[str] = mapped_column(String(200), nullable=False)

    title: Mapped[str] = mapped_column(String(300), nullable=False)
    location: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    country: Mapped[Optional[str]] = mapped_column(String(8), nullable=True, index=True)
    city: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)

    job_type: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    seniority: Mapped[Optional[str]] = mapped_column(String(32), nullable=True, index=True)
    work_arrangement: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)

    salary_min: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    salary_max: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    currency: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    salary_period: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    is_negotiable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    description: Mapped[str] = mapped_column(Text, nullable=False)
    requirements: Mapped[Optional[List[str]]] = mapped_column(JSON, nullable=True)
    languages: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)

    experience_min_years: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    experience_max_years: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    posted_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    scraped_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, index=True
    )
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, index=True
    )
    expiry_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    is_remote: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_salary_info: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    company_ref: Mapped[Optional[CompanyRecord]] = relationship(back_populates="jobs")
    skills_rel: Mapped[List["JobSkillRecord"]] = relationship(
        back_populates="job",
        cascade="all, delete-orphan",
    )


class JobSkillRecord(Base):
    """Many-to-many join table mapping jobs to canonical skills."""

    __tablename__ = "job_skills"

    job_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("jobs.job_id", ondelete="CASCADE"), primary_key=True
    )
    skill: Mapped[str] = mapped_column(String(100), primary_key=True, index=True)

    job: Mapped[JobRecord] = relationship(back_populates="skills_rel")


class PipelineRunRecord(Base):
    """Audit log table for ETL pipeline executions."""

    __tablename__ = "pipeline_runs"

    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    start_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, index=True
    )
    end_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)

    scrapers_run: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    jobs_extracted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    jobs_transformed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    jobs_loaded: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    errors_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    errors: Mapped[List[Any]] = mapped_column(JSON, nullable=False, default=list)
    warnings: Mapped[List[Any]] = mapped_column(JSON, nullable=False, default=list)
