"""Pydantic response and request schemas for the FastAPI web backend."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class JobSummaryResponse(BaseModel):
    """Compact job representation for explorer list cards."""

    job_id: str
    source: str
    source_url: str
    title: str
    company: str
    location: Optional[str] = None
    country: Optional[str] = None
    city: Optional[str] = None
    job_type: Optional[str] = None
    seniority: Optional[str] = None
    work_arrangement: Optional[str] = None
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    currency: Optional[str] = None
    salary_period: Optional[str] = None
    skills: List[str] = Field(default_factory=list)
    languages: List[str] = Field(default_factory=list)
    posted_date: Optional[datetime] = None
    scraped_at: datetime
    is_active: bool
    is_remote: bool
    has_salary_info: bool


class JobDetailResponse(JobSummaryResponse):
    """Full job listing details including description and lifecycle timestamps."""

    description: str
    requirements: Optional[List[str]] = None
    experience_min_years: Optional[int] = None
    experience_max_years: Optional[int] = None
    first_seen_at: datetime
    last_seen_at: datetime


class JobsPageResponse(BaseModel):
    """Paginated response for GET /api/jobs."""

    total: int
    limit: int
    offset: int
    items: List[JobSummaryResponse]


class CountBucket(BaseModel):
    """Label + count bucket for analytics charts."""

    name: str
    count: int


class SalaryCurrencyStats(BaseModel):
    """Aggregated salary statistics per currency."""

    currency: str
    count: int
    avg_min: Optional[float] = None
    avg_max: Optional[float] = None


class AnalyticsResponse(BaseModel):
    """MENA job-market analytics payload."""

    total_jobs: int
    active_jobs: int
    remote_jobs: int
    jobs_with_salary: int
    total_companies: int
    top_skills: List[CountBucket]
    by_country: List[CountBucket]
    by_seniority: List[CountBucket]
    top_companies: List[CountBucket]
    salary_by_currency: List[SalaryCurrencyStats]


class SiteInfoResponse(BaseModel):
    """Status of a configured job-board adapter."""

    name: str
    registered: bool
    enabled: bool
    fetch_mode: str = "http"
    base_url: str = ""
    rate_limit: int = 10


class PipelineRunRequest(BaseModel):
    """Request payload for POST /api/pipeline/run."""

    sites: Optional[List[str]] = Field(
        default=None,
        description="Site keys to scrape; omit or null for all enabled & registered sites",
    )
    pages: int = Field(default=1, ge=1, le=20)
    export_csv: bool = False
    export_parquet: bool = False
    mark_stale: bool = False


class PipelineTriggerResponse(BaseModel):
    """Acknowledgement returned when a background ETL run is queued."""

    accepted: bool
    message: str
    sites: List[str]
    pages: int


class PipelineRunResponse(BaseModel):
    """Serialized PipelineRun audit entry."""

    run_id: str
    start_time: datetime
    end_time: Optional[datetime] = None
    status: str
    scrapers_run: List[str] = Field(default_factory=list)
    jobs_extracted: int = 0
    jobs_transformed: int = 0
    jobs_loaded: int = 0
    errors_count: int = 0
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
