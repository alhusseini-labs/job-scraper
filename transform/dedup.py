"""Exact and cross-board deduplication for normalized job listings."""

from __future__ import annotations

import hashlib
from typing import Dict, List, Sequence, Tuple

from core.models import JobListing
from transform.text_normalization import normalize_arabic_for_matching


def compute_content_hash(job: JobListing) -> str:
    """Compute a deterministic SHA-256 hash of a job's core semantic fields."""
    parts = (
        normalize_arabic_for_matching(job.title),
        normalize_arabic_for_matching(job.company),
        normalize_arabic_for_matching(job.city or job.location or ""),
        normalize_arabic_for_matching(job.description),
    )
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def canonical_dedup_key(job: JobListing) -> str:
    """Build a cross-board deduplication key on normalized (title, company, place)."""
    title = normalize_arabic_for_matching(job.title)
    company = normalize_arabic_for_matching(job.company)
    place = normalize_arabic_for_matching(job.city or job.country or job.location or "")
    return f"{title}|{company}|{place}"


def _richness_score(job: JobListing) -> int:
    """Score how complete a listing is so deduplication retains the richest record."""
    score = len(job.description)
    score += len(job.skills) * 25
    if job.has_salary_info:
        score += 100
    if job.seniority is not None:
        score += 30
    if job.posted_date is not None:
        score += 20
    if job.city is not None:
        score += 15
    return score


def deduplicate_jobs(jobs: Sequence[JobListing]) -> Tuple[List[JobListing], int]:
    """Deduplicate by job_id and canonical (title, company, place) key, keeping richest records."""
    by_id: Dict[str, JobListing] = {}
    for job in jobs:
        existing = by_id.get(job.job_id)
        if existing is None or _richness_score(job) > _richness_score(existing):
            by_id[job.job_id] = job

    by_canonical: Dict[str, JobListing] = {}
    for job in by_id.values():
        key = canonical_dedup_key(job)
        existing = by_canonical.get(key)
        if existing is None or _richness_score(job) > _richness_score(existing):
            by_canonical[key] = job

    unique = list(by_canonical.values())
    duplicates_removed = len(jobs) - len(unique)
    return unique, duplicates_removed
