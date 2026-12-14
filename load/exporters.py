"""CSV and date-partitioned Parquet exporters for normalized job listings."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import pandas as pd

from core.exceptions import LoadError
from core.models import JobListing


def _flatten_job(job: JobListing, *, stringify_lists: bool = False) -> Dict[str, Any]:
    skills_val: Any = "|".join(job.skills) if stringify_lists else list(job.skills)
    langs_val: Any = "|".join(job.languages) if stringify_lists else list(job.languages)
    return {
        "job_id": job.job_id,
        "source": job.source,
        "source_url": str(job.source_url),
        "content_hash": job.content_hash,
        "title": job.title,
        "company": job.company,
        "location": job.location,
        "country": job.country,
        "city": job.city,
        "job_type": str(job.job_type) if job.job_type is not None else None,
        "seniority": str(job.seniority) if job.seniority is not None else None,
        "work_arrangement": job.work_arrangement,
        "salary_min": job.salary_min,
        "salary_max": job.salary_max,
        "currency": str(job.currency) if job.currency is not None else None,
        "salary_period": job.salary.period if job.salary is not None else None,
        "is_negotiable": job.salary.is_negotiable if job.salary is not None else False,
        "experience_min_years": job.experience.min_years if job.experience is not None else None,
        "experience_max_years": job.experience.max_years if job.experience is not None else None,
        "skills": skills_val,
        "languages": langs_val,
        "posted_date": job.posted_date.isoformat() if job.posted_date else None,
        "scraped_at": job.scraped_at.isoformat() if job.scraped_at else None,
        "first_seen_at": job.first_seen_at.isoformat() if job.first_seen_at else None,
        "last_seen_at": job.last_seen_at.isoformat() if job.last_seen_at else None,
        "is_active": job.is_active,
        "is_remote": bool(job.is_remote),
        "has_salary_info": job.has_salary_info,
        "description": job.description,
    }


def jobs_to_dataframe(
    jobs: Sequence[JobListing],
    *,
    stringify_lists: bool = False,
) -> pd.DataFrame:
    """Convert a sequence of JobListing models into a flat analytics DataFrame."""
    rows: List[Dict[str, Any]] = [
        _flatten_job(job, stringify_lists=stringify_lists) for job in jobs
    ]
    return pd.DataFrame(rows)


def export_to_csv(jobs: Sequence[JobListing], output_path: Path) -> Path:
    """Export JobListing records to a UTF-8 CSV file."""
    try:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        df = jobs_to_dataframe(jobs, stringify_lists=True)
        df.to_csv(output_path, index=False, encoding="utf-8")
        return output_path
    except Exception as exc:
        raise LoadError(f"Failed to export CSV to {output_path}: {exc}") from exc


def export_to_parquet(
    jobs: Sequence[JobListing],
    output_dir: Path,
    *,
    partition_date: Optional[str] = None,
    filename: str = "jobs.parquet",
) -> Path:
    """Export JobListing records to a date-partitioned Parquet file (dt=YYYY-MM-DD)."""
    dt = partition_date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    target_path = Path(output_dir) / f"dt={dt}" / filename
    target_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        df = jobs_to_dataframe(jobs, stringify_lists=False)
        df.to_parquet(target_path, index=False, engine="pyarrow")
        return target_path
    except ImportError as exc:
        raise LoadError(
            "Parquet export requires 'pyarrow'. Install it with `pip install pyarrow`."
        ) from exc
    except Exception as exc:
        raise LoadError(f"Failed to export Parquet to {target_path}: {exc}") from exc
