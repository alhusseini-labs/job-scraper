"""Scraper for public Dr.Job UAE listing pages."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import logging
import re
from typing import Any, ClassVar, Mapping, Optional, Tuple
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from dateutil import parser as dateutil_parser
from pydantic import HttpUrl, TypeAdapter, ValidationError as PydanticValidationError

from core.exceptions import ScraperError
from core.models import JobListing, JobType
from extract.base import BaseScraper
from extract.registry import register_scraper
from extract.utils.fetch import fetch
from extract.utils.robots import ensure_same_site

logger = logging.getLogger(__name__)

_JOB_TYPE_MAP: dict[str, JobType] = {
    "full time": JobType.FULL_TIME,
    "full-time": JobType.FULL_TIME,
    "full_time": JobType.FULL_TIME,
    "part time": JobType.PART_TIME,
    "part-time": JobType.PART_TIME,
    "part_time": JobType.PART_TIME,
    "contract": JobType.CONTRACT,
    "internship": JobType.INTERNSHIP,
    "intern": JobType.INTERNSHIP,
    "freelance": JobType.FREELANCE,
    "temporary": JobType.TEMPORARY,
    "temp": JobType.TEMPORARY,
}

_RELATIVE_TIME_RE = re.compile(
    r"(?P<value>\d+)\s*(?P<unit>minute|min|hour|hr|day|week|month)s?\s*ago",
    re.IGNORECASE,
)


@register_scraper("drjobs")
class DrJobsScraper(BaseScraper):
    """Adapter for public Dr.Job UAE listing pages."""

    site_name: ClassVar[str] = "drjobs"
    required_selectors: ClassVar[Tuple[str, ...]] = (
        "job_card",
        "job_link",
        "title",
        "company",
        "description",
    )

    def parse_listing_page(
        self,
        html: str,
        page_url: str,
        page_number: int,
    ) -> tuple[list[JobListing], Optional[str]]:
        soup = BeautifulSoup(html, "html.parser")
        cards = soup.select(self.selectors["job_card"])
        if not cards:
            if page_number == 1:
                logger.warning("No Dr.Job cards matched selector %r", self.selectors["job_card"])
            return [], None

        jobs: list[JobListing] = []
        for card in cards:
            job = _parse_card(card, self.selectors, self.base_url)
            if job is not None:
                jobs.append(job)

        next_link = soup.select_one('link[rel="next"][href]')
        next_url = urljoin(page_url, str(next_link["href"])) if next_link is not None else None
        return jobs, next_url


def scrape_jobs(
    pages: int = 1,
    *,
    site_config: Optional[Mapping[str, Any]] = None,
) -> list[JobListing]:
    """Scrape and validate Dr.Job listings from the configured public pages."""
    scraper = DrJobsScraper(site_config=site_config, fetch_fn=fetch)
    return scraper.scrape(pages=pages)


def _parse_card(
    card: Any,
    selectors: Mapping[str, str],
    base_url: str,
) -> Optional[JobListing]:
    title = _selected_text(card, selectors["title"])
    company = _selected_text(card, selectors["company"])
    description = _selected_text(card, selectors["description"])
    link = card.select_one(selectors["job_link"])

    if not title or not company or not description or link is None:
        logger.warning("Skipping Dr.Job card with missing title, company, description, or URL")
        return None

    source_url = urljoin(base_url, str(link["href"]))
    try:
        ensure_same_site(base_url, source_url)
    except ScraperError:
        logger.warning("Skipping Dr.Job listing with an external URL: %s", source_url)
        return None

    location = _selected_text(card, selectors.get("location"))
    posted_date_text = _selected_text(card, selectors.get("posted_date"))
    job_type_text = _selected_text(card, selectors.get("job_type"))

    job_id = _stable_job_id(source_url)
    description = re.sub(r"\*\*(.*?)\*\*", r"\1 ", description)
    description = re.sub(r"\*", "", description).strip()

    now_utc = datetime.now(timezone.utc)
    posted_date = _parse_posted_date(posted_date_text, reference_time=now_utc)
    job_type = _parse_job_type(job_type_text)
    content_hash = _compute_content_hash(title, company, location, description)

    try:
        return JobListing(
            job_id=job_id,
            source="drjobs",
            source_url=TypeAdapter(HttpUrl).validate_python(source_url),
            content_hash=content_hash,
            title=title,
            company=company,
            location=location or None,
            job_type=job_type,
            description=description,
            posted_date=posted_date,
            scraped_at=now_utc,
        )
    except PydanticValidationError as exc:
        logger.warning("Skipping invalid Dr.Job listing %s: %s", source_url, exc)
        return None


def _selected_text(element: Any, selector: Optional[str]) -> str:
    if not selector:
        return ""
    selected = element.select_one(selector)
    return selected.get_text(" ", strip=True) if selected else ""


def _parse_job_type(raw_text: str) -> Optional[JobType]:
    if not raw_text:
        return None
    normalized = " ".join(raw_text.lower().split())
    return _JOB_TYPE_MAP.get(normalized)


def _parse_posted_date(
    raw_text: str,
    *,
    reference_time: Optional[datetime] = None,
) -> Optional[datetime]:
    if not raw_text:
        return None

    ref = reference_time or datetime.now(timezone.utc)
    cleaned = " ".join(raw_text.strip().lower().split())
    cleaned = re.sub(r"^posted\s*:?\s*", "", cleaned)

    if cleaned in ("today", "just now"):
        return ref
    if cleaned == "yesterday":
        return ref - timedelta(days=1)

    match = _RELATIVE_TIME_RE.search(cleaned)
    if match:
        value = int(match.group("value"))
        unit = match.group("unit").lower()
        if unit in ("minute", "min"):
            return ref - timedelta(minutes=value)
        if unit in ("hour", "hr"):
            return ref - timedelta(hours=value)
        if unit == "day":
            return ref - timedelta(days=value)
        if unit == "week":
            return ref - timedelta(weeks=value)
        if unit == "month":
            return ref - timedelta(days=value * 30)

    try:
        parsed = dateutil_parser.parse(raw_text, fuzzy=True)
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        logger.debug("Unable to parse posted_date %r", raw_text)
        return None


def _stable_job_id(source_url: str) -> str:
    slug = source_url.rstrip("/").rsplit("/", 1)[-1]
    native_id = slug.rsplit("-", 1)[-1]
    if native_id.isalnum() and len(native_id) >= 8:
        return f"drjobs_{native_id}"
    digest = hashlib.sha256(source_url.encode("utf-8")).hexdigest()[:20]
    return f"drjobs_{digest}"


def _compute_content_hash(title: str, company: str, location: str, description: str) -> str:
    payload = "|".join(
        part.strip().lower() for part in (title, company, location or "", description)
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
