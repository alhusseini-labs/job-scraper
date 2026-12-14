"""
Core data models for the job scraper pipeline.
"""

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator


class JobType(str, Enum):
    """Enumeration of job types."""

    FULL_TIME = "full_time"
    PART_TIME = "part_time"
    CONTRACT = "contract"
    INTERNSHIP = "internship"
    FREELANCE = "freelance"
    TEMPORARY = "temporary"


class SeniorityLevel(str, Enum):
    """Enumeration of seniority levels."""

    ENTRY = "entry"
    JUNIOR = "junior"
    MID = "mid"
    SENIOR = "senior"
    LEAD = "lead"
    MANAGER = "manager"
    DIRECTOR = "director"
    EXECUTIVE = "executive"


class Currency(str, Enum):
    """Enumeration of currencies across MENA and international job boards."""

    EGP = "EGP"  # Egyptian Pound
    AED = "AED"  # UAE Dirham
    SAR = "SAR"  # Saudi Riyal
    KWD = "KWD"  # Kuwaiti Dinar
    QAR = "QAR"  # Qatari Riyal
    OMR = "OMR"  # Omani Rial
    BHD = "BHD"  # Bahraini Dinar
    JOD = "JOD"  # Jordanian Dinar
    USD = "USD"  # US Dollar
    EUR = "EUR"  # Euro


class SalaryInfo(BaseModel):
    """Salary information model."""

    min_amount: Optional[float] = Field(None, ge=0, description="Minimum salary amount")
    max_amount: Optional[float] = Field(None, ge=0, description="Maximum salary amount")
    currency: Optional[Currency] = None  # Currency of the salary
    period: Optional[str] = None  # e.g., 'monthly', 'yearly', 'hourly'
    is_negotiable: bool = False  # Indicates if the salary is negotiable
    original_text: Optional[str] = None  # Original salary text from the listing

    @model_validator(mode="after")
    def validate_salary_range(self) -> "SalaryInfo":
        if (
            self.min_amount is not None
            and self.max_amount is not None
            and self.min_amount > self.max_amount
        ):
            raise ValueError("min_amount cannot be greater than max_amount")
        return self

    def __str__(self) -> str:
        """String representation of the SalaryInfo."""
        if self.min_amount is not None and self.max_amount is not None:
            return f"{self.min_amount} - {self.max_amount} {self.currency or ''} ({self.period})"
        if self.min_amount is not None:
            return f"From {self.min_amount} {self.currency or ''} ({self.period})"
        if self.original_text:
            return self.original_text
        return "Salary not specified"


class ExperienceRequirement(BaseModel):
    """Experience requirements model."""

    min_years: Optional[int] = Field(None, ge=0, le=50)
    max_years: Optional[int] = Field(None, ge=0, le=50)
    original_text: Optional[str] = None  # Original experience text from the listing

    @model_validator(mode="after")
    def validate_experience_range(self) -> "ExperienceRequirement":
        """Ensure min <= max if both present."""
        if (
            self.min_years is not None
            and self.max_years is not None
            and self.min_years > self.max_years
        ):
            raise ValueError("min_years cannot be greater than max_years")
        return self

    def __str__(self) -> str:
        """Human-readable experience string."""
        if self.min_years is not None and self.max_years is not None:
            return f"{self.min_years}-{self.max_years} years"
        if self.min_years is not None:
            return f"{self.min_years}+ years"
        if self.original_text:
            return self.original_text
        return "Not specified"


class Company(BaseModel):
    """Company information model."""

    name: str = Field(..., min_length=1, max_length=200)
    industry: Optional[str] = Field(None, max_length=100)
    size: Optional[str] = None  # e.g., '50-100 employees'
    location: Optional[str] = None
    website: Optional[HttpUrl] = None

    @field_validator("name")
    @classmethod
    def clean_company_name(cls, v: str) -> str:
        """Clean company name."""
        return " ".join(v.split()).strip()

    def __str__(self) -> str:
        return self.name


class JobListing(BaseModel):
    """
    Standardized job listing model.

    Represents a job listing from any source, normalized to a common schema.
    """

    # Identifiers and Metadata
    job_id: str = Field(..., description="Unique job identifier (site_jobid)")
    source: str = Field(..., description="Job board source (e.g., 'drjobs', 'wuzzuf')")
    source_url: HttpUrl = Field(..., description="Original job posting URL")
    content_hash: Optional[str] = Field(
        default=None, description="Deterministic hash for deduplication & change detection"
    )

    # Basic Job Information
    title: str = Field(..., description="Job title")
    company: str = Field(..., description="Name of the hiring company")
    location: Optional[str] = None
    country: Optional[str] = Field(default=None, description="Normalized country code or name")
    city: Optional[str] = Field(default=None, description="Normalized city name")

    # Job Details
    job_type: Optional[JobType] = None
    seniority: Optional[SeniorityLevel] = None
    work_arrangement: Optional[str] = Field(default=None, description="Remote, Hybrid, On-site")

    # Salary Information
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary: Optional[SalaryInfo] = None
    currency: Optional[Currency] = None

    # Job Description and Requirements
    description: str = Field(..., description="Full job description")
    requirements: Optional[List[str]] = None

    # Metadata
    skills: List[str] = Field(default_factory=list)
    languages: List[str] = Field(default_factory=list)
    experience: Optional[ExperienceRequirement] = None

    # Dates & Lifecycle
    posted_date: Optional[datetime] = None
    scraped_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="Timestamp when the job was scraped (UTC)",
    )
    first_seen_at: Optional[datetime] = None
    last_seen_at: Optional[datetime] = None
    expiry_date: Optional[datetime] = None

    # Quality Indicators
    is_active: bool = Field(
        default=True, description="Indicates if the job listing is still active"
    )
    is_remote: Optional[bool] = Field(
        default=False, description="Indicates if the job is remote"
    )
    has_salary_info: bool = False

    @field_validator("title", "company", "description")
    @classmethod
    def not_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Field cannot be empty")
        return v

    @field_validator("title", "company", "description")
    @classmethod
    def clean_whitespace(cls, v: str) -> str:
        if isinstance(v, str):
            return " ".join(v.split())
        return v

    @field_validator("job_id", "source", "source_url")
    @classmethod
    def validate_non_empty(cls, v: Any) -> Any:
        s = str(v) if v is not None else ""
        if not s or not s.strip():
            raise ValueError("Field cannot be empty")
        return v

    @field_validator("job_id")
    @classmethod
    def validate_job_id(cls, v: str) -> str:
        if not v or not v.strip() or " " in v:
            raise ValueError("job_id cannot be empty or contain spaces")

        v = v.strip()
        if "-" in v:
            raise ValueError("job_id must not contain '-'")
        return v

    @field_validator("skills", "languages")
    @classmethod
    def clean_list_items(cls, v: Optional[List[str]]) -> List[str]:
        if v is None:
            return []
        cleaned = [item.strip() for item in v if item and item.strip()]
        return list(dict.fromkeys(cleaned))

    @model_validator(mode="after")
    def set_computed_flags(self) -> "JobListing":
        """Set computed flags based on available data."""
        if self.salary is None and (self.salary_min is not None or self.salary_max is not None):
            self.salary = SalaryInfo(
                min_amount=self.salary_min,
                max_amount=self.salary_max,
                currency=self.currency,
            )

        self.has_salary_info = bool(
            self.salary
            and (self.salary.min_amount is not None or self.salary.max_amount is not None)
        )

        self.is_remote = (
            self.work_arrangement is not None and self.work_arrangement.lower() == "remote"
        )

        return self

    model_config = ConfigDict(
        str_strip_whitespace=True,
        use_enum_values=True,
    )

    def __str__(self) -> str:
        """String representation of the JobListing."""
        return f"JobListing({self.job_id}: {self.title} at {self.company})"

    def __repr__(self) -> str:
        """Detailed representation of the JobListing."""
        return (
            f"JobListing(job_id={self.job_id}, title={self.title}, "
            f"company={self.company}, source={self.source})"
        )

    def to_dict(self) -> Dict[str, Any]:
        """Convert JobListing to a dictionary."""
        return self.model_dump()


class ScraperConfig(BaseModel):
    """Configuration model for a job board scraper."""

    name: str = Field(..., description="Name of the scraper")
    enabled: bool = Field(True, description="Indicates if the scraper is enabled")
    base_url: str = Field(..., description="Base URL of the job board to scrape")
    search_url: Optional[str] = Field(None, description="Search/listing entry URL")
    fetch_mode: Literal["http", "api", "browser"] = Field(
        default="http", description="Fetch transport: http, api, or browser (Playwright)"
    )
    rate_limit: int = Field(10, description="Maximum number of requests per minute")
    max_pages: int = Field(50, description="Maximum listing pages to fetch per run")
    user_agent: str = Field(
        default="job-scraper-bot/0.1 (+https://github.com/husseini2000/job-scraper)",
        description="User-Agent string for HTTP requests",
    )
    request_timeout: int = Field(30, description="Timeout for HTTP requests in seconds")
    max_retries: int = Field(3, description="Maximum number of retries for failed requests")
    scrape_interval: int = Field(60, description="Interval between scrapes in seconds")
    requires_auth: bool = False
    auth_credentials: Optional[Dict[str, str]] = None
    selectors: Dict[str, str] = Field(default_factory=dict)

    @field_validator("user_agent")
    @classmethod
    def validate_user_agent(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("User-Agent cannot be empty")
        return v

    @field_validator("rate_limit", "max_pages", "request_timeout", "max_retries", "scrape_interval")
    @classmethod
    def validate_positive(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("Value must be positive")
        return v

    model_config = ConfigDict(
        str_strip_whitespace=True,
        use_enum_values=True,
    )

    def __str__(self) -> str:
        """String representation of the ScraperConfig."""
        return f"ScraperConfig({self.name}, enabled={self.enabled}, base_url={self.base_url})"


class PipelineRun(BaseModel):
    """Model for tracking pipeline execution."""

    run_id: str
    start_time: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    end_time: Optional[datetime] = None
    status: str = Field("running", pattern="^(running|success|failed|partial)$")

    # Statistics
    scrapers_run: List[str] = Field(default_factory=list)
    jobs_extracted: int = 0
    jobs_transformed: int = 0
    jobs_loaded: int = 0
    errors_count: int = 0

    # Details
    errors: List[str] = Field(default_factory=list, max_length=1000)
    warnings: List[str] = Field(default_factory=list, max_length=1000)

    @property
    def duration_seconds(self) -> Optional[float]:
        """Calculate run duration in seconds."""
        if self.end_time:
            return (self.end_time - self.start_time).total_seconds()
        return None

    @property
    def success_rate(self) -> float:
        """Calculate success rate."""
        if self.jobs_extracted == 0:
            return 0.0
        return (self.jobs_loaded / self.jobs_extracted) * 100

    def __str__(self) -> str:
        return f"PipelineRun({self.run_id}, status={self.status})"
