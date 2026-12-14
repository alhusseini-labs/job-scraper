"""Unit tests for the bilingual MENA transform layer."""

from __future__ import annotations

import json

from core.models import Currency, JobListing
from transform import TransformPipeline
from transform.extractors import (
    LocationNormalizer,
    SalaryExtractor,
    SeniorityExtractor,
    SkillExtractor,
)
from transform.text_normalization import (
    clean_text,
    convert_arabic_digits,
    detect_languages,
    normalize_arabic_for_matching,
    scrub_pii,
)


def test_text_normalization_and_pii_scrubbing():
    raw = (
        "<p>**Senior Data Engineer** — Contact hr@example.com or +971 50 123 4567. "
        "Salary 15000 - 20000 AED.</p>"
    )
    cleaned = scrub_pii(clean_text(raw))

    assert "<p>" not in cleaned
    assert "[REDACTED_EMAIL]" in cleaned
    assert "[REDACTED_PHONE]" in cleaned
    assert "15000 - 20000 AED" in cleaned
    assert convert_arabic_digits("١٥٠٠٠ إلى ٢٠٠٠٠") == "15000 إلى 20000"
    assert normalize_arabic_for_matching("القَاهِرَة") == "القاهره"
    assert detect_languages("Python مهندس بيانات") == ["en", "ar"]


def test_salary_extractor_english_and_arabic():
    extractor = SalaryExtractor()

    en_salary = extractor.extract("Compensation: 15,000 - 22,000 AED per month, negotiable.")
    assert en_salary is not None
    assert en_salary.min_amount == 15000.0
    assert en_salary.max_amount == 22000.0
    assert en_salary.currency == Currency.AED
    assert en_salary.period == "monthly"
    assert en_salary.is_negotiable is True

    ar_salary = extractor.extract("الراتب من ١٨٠٠٠ إلى ٢٥٠٠٠ جنيه شهرياً")
    assert ar_salary is not None
    assert ar_salary.min_amount == 18000.0
    assert ar_salary.max_amount == 25000.0
    assert ar_salary.currency == Currency.EGP
    assert ar_salary.period == "monthly"

    min_only = extractor.extract("Starting from 12,000 SAR monthly")
    assert min_only is not None
    assert min_only.min_amount == 12000.0
    assert min_only.max_amount is None
    assert min_only.currency == Currency.SAR


def test_seniority_and_experience_extractor():
    extractor = SeniorityExtractor()

    exp_en = extractor.extract_experience("Requires 3-5 years of ETL experience.")
    assert exp_en is not None
    assert exp_en.min_years == 3
    assert exp_en.max_years == 5

    exp_ar = extractor.extract_experience("مطلوب خبرة 4 إلى 6 سنوات في هندسة البيانات")
    assert exp_ar is not None
    assert exp_ar.min_years == 4
    assert exp_ar.max_years == 6

    assert extractor.extract_seniority("Senior Data Engineer", exp_en) == "senior"
    assert extractor.extract_seniority("مهندس بيانات مبتدئ") in ("entry", "junior")
    assert extractor.extract_seniority("Data Engineer", exp_en) == "mid"


def test_location_normalizer_and_skill_extractor():
    loc = LocationNormalizer()
    uae = loc.normalize("Dubai - UAE", fallback_text="Hybrid role in Dubai")
    assert uae.country == "AE"
    assert uae.city == "Dubai"
    assert uae.work_arrangement == "Hybrid"

    egypt = loc.normalize("القاهرة، مصر", fallback_text="عمل عن بعد")
    assert egypt.country == "EG"
    assert egypt.city == "Cairo"
    assert egypt.work_arrangement == "Remote"

    skills = SkillExtractor().extract(
        "Build PySpark, Airflow, dbt, and PostgreSQL pipelines on AWS using Docker and CI/CD."
    )
    assert set(skills) >= {
        "Apache Spark",
        "Apache Airflow",
        "dbt",
        "PostgreSQL",
        "AWS",
        "Docker",
        "CI/CD",
    }


def test_transform_pipeline_enriches_deduplicates_and_quarantines(tmp_path):
    pipeline = TransformPipeline()

    rich_job = JobListing(
        job_id="drjobs_001",
        source="drjobs",
        source_url="https://drjobs.ae/jobs/1",
        title="Senior Data Engineer",
        company="MENA Tech",
        location="Dubai - UAE",
        description=(
            "Remote role. Build Python, SQL, Apache Airflow, and dbt pipelines on AWS. "
            "Requires 5+ years experience. Salary 18,000 - 24,000 AED monthly. "
            "Apply via recruiter@menatech.ae."
        ),
    )
    # Cross-board duplicate of the same role with less info
    sparse_duplicate = JobListing(
        job_id="wuzzuf_999",
        source="wuzzuf",
        source_url="https://wuzzuf.net/jobs/999",
        title="Senior Data Engineer",
        company="MENA Tech",
        location="Dubai",
        description="Build data pipelines.",
    )
    invalid_raw = {"job_id": "", "source": "drjobs", "title": "", "company": "Bad"}

    quarantine_file = tmp_path / "quarantine.jsonl"
    result = pipeline.transform_batch(
        [sparse_duplicate, rich_job, invalid_raw],
        quarantine_path=quarantine_file,
    )

    assert len(result.jobs) == 1
    assert result.duplicates_removed == 1
    assert len(result.quarantined) == 1
    assert quarantine_file.exists()
    quarantined_line = json.loads(quarantine_file.read_text(encoding="utf-8"))
    assert "reason" in quarantined_line

    enriched = result.jobs[0]
    assert enriched.job_id == "drjobs_001"
    assert enriched.country == "AE"
    assert enriched.city == "Dubai"
    assert enriched.is_remote is True
    assert enriched.seniority == "senior"
    assert enriched.has_salary_info is True
    assert enriched.salary_min == 18000.0
    assert enriched.salary_max == 24000.0
    assert enriched.currency == "AED"
    assert "[REDACTED_EMAIL]" in enriched.description
    assert "Python" in enriched.skills
    assert "dbt" in enriched.skills
    assert enriched.content_hash is not None
