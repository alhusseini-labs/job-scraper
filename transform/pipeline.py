"""End-to-end transformation pipeline with quality gate and quarantine support."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import logging
from pathlib import Path
from typing import Any, List, Mapping, Optional, Sequence, Union

from pydantic import ValidationError as PydanticValidationError

from core.models import JobListing
from transform.dedup import compute_content_hash, deduplicate_jobs
from transform.extractors import (
    LocationNormalizer,
    SalaryExtractor,
    SeniorityExtractor,
    SkillExtractor,
)
from transform.text_normalization import clean_text, detect_languages, scrub_pii

logger = logging.getLogger(__name__)


@dataclass
class QuarantinedRecord:
    """Record rejected by the transform quality gate."""

    raw_record: Any
    reason: str


@dataclass
class TransformResult:
    """Output of TransformPipeline.transform_batch()."""

    jobs: List[JobListing] = field(default_factory=list)
    quarantined: List[QuarantinedRecord] = field(default_factory=list)
    duplicates_removed: int = 0


class TransformPipeline:
    """Normalize, enrich, scrub PII, validate, and deduplicate raw job listings."""

    def __init__(
        self,
        *,
        salary_extractor: Optional[SalaryExtractor] = None,
        seniority_extractor: Optional[SeniorityExtractor] = None,
        location_normalizer: Optional[LocationNormalizer] = None,
        skill_extractor: Optional[SkillExtractor] = None,
    ) -> None:
        self.salary_extractor = salary_extractor or SalaryExtractor()
        self.seniority_extractor = seniority_extractor or SeniorityExtractor()
        self.location_normalizer = location_normalizer or LocationNormalizer()
        self.skill_extractor = skill_extractor or SkillExtractor()

    def transform_job(self, job: JobListing) -> JobListing:
        """Clean, scrub PII, and enrich a single validated JobListing."""
        cleaned_title = clean_text(job.title)
        cleaned_company = clean_text(job.company)
        cleaned_description = scrub_pii(clean_text(job.description))
        cleaned_location = clean_text(job.location) if job.location else None

        combined_text = f"{cleaned_title} {cleaned_description}"

        languages = job.languages or detect_languages(combined_text)
        skills = sorted(set(job.skills) | set(self.skill_extractor.extract(combined_text)))

        experience = job.experience or self.seniority_extractor.extract_experience(
            cleaned_description
        )
        seniority = job.seniority or self.seniority_extractor.extract_seniority(
            cleaned_title, experience=experience
        )

        salary = job.salary or self.salary_extractor.extract(cleaned_description)
        salary_min = (
            job.salary_min
            if job.salary_min is not None
            else (salary.min_amount if salary is not None else None)
        )
        salary_max = (
            job.salary_max
            if job.salary_max is not None
            else (salary.max_amount if salary is not None else None)
        )
        currency = (
            job.currency
            if job.currency is not None
            else (salary.currency if salary is not None else None)
        )

        norm_loc = self.location_normalizer.normalize(
            cleaned_location,
            fallback_text=combined_text,
        )
        country = job.country or norm_loc.country
        city = job.city or norm_loc.city
        work_arrangement = job.work_arrangement or norm_loc.work_arrangement

        updated = job.model_copy(
            update={
                "title": cleaned_title,
                "company": cleaned_company,
                "description": cleaned_description,
                "location": cleaned_location,
                "country": country,
                "city": city,
                "work_arrangement": work_arrangement,
                "languages": languages,
                "skills": skills,
                "experience": experience,
                "seniority": seniority,
                "salary": salary,
                "salary_min": salary_min,
                "salary_max": salary_max,
                "currency": currency,
                "first_seen_at": job.first_seen_at or job.scraped_at,
                "last_seen_at": job.last_seen_at or job.scraped_at,
            }
        )
        # Re-run model validators (computed flags like has_salary_info, is_remote)
        validated = JobListing.model_validate(updated.model_dump())
        validated.content_hash = compute_content_hash(validated)
        return validated

    def transform_batch(
        self,
        records: Sequence[Union[JobListing, Mapping[str, Any]]],
        *,
        quarantine_path: Optional[Path] = None,
    ) -> TransformResult:
        """Transform a batch of raw records, quarantining invalid items and deduplicating."""
        transformed: List[JobListing] = []
        quarantined: List[QuarantinedRecord] = []

        for record in records:
            try:
                job = (
                    record
                    if isinstance(record, JobListing)
                    else JobListing.model_validate(record)
                )
                transformed.append(self.transform_job(job))
            except (PydanticValidationError, ValueError) as exc:
                raw_payload = (
                    record.model_dump(mode="json") if isinstance(record, JobListing) else record
                )
                quarantined.append(QuarantinedRecord(raw_record=raw_payload, reason=str(exc)))
                logger.warning("Quarantined invalid job record: %s", exc)

        unique_jobs, duplicates_removed = deduplicate_jobs(transformed)

        if quarantine_path is not None and quarantined:
            _write_quarantine(quarantined, quarantine_path)

        return TransformResult(
            jobs=unique_jobs,
            quarantined=quarantined,
            duplicates_removed=duplicates_removed,
        )


def _write_quarantine(records: Sequence[QuarantinedRecord], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for item in records:
            payload = {"reason": item.reason, "record": item.raw_record}
            handle.write(json.dumps(payload, ensure_ascii=False, default=str))
            handle.write("\n")
