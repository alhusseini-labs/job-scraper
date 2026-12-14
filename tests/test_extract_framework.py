"""Unit tests for shared extraction framework: RobotsPolicy, BaseScraper, and registry."""

from __future__ import annotations

from typing import ClassVar, Optional, Tuple

import pytest

from core.exceptions import ScraperError
from core.models import JobListing
from extract.base import BaseScraper
from extract.registry import create_scraper, get_scraper_class, list_registered_scrapers
from extract.utils.robots import RobotsPolicy, ensure_same_site


class _DummyScraper(BaseScraper):
    site_name: ClassVar[str] = "dummy"
    required_selectors: ClassVar[Tuple[str, ...]] = ("job_card",)

    def parse_listing_page(
        self,
        html: str,
        page_url: str,
        page_number: int,
    ) -> tuple[list[JobListing], Optional[str]]:
        job = JobListing(
            job_id=f"dummy_{page_number}",
            source="dummy",
            source_url=f"https://example.com/jobs/{page_number}",
            title=f"Engineer {page_number}",
            company="Acme",
            description="Build systems",
        )
        # Deliberately loop back to page_url on page 2 to test loop guard
        next_url = page_url if page_number == 2 else "https://example.com/jobs?page=2"
        return [job], next_url


def test_robots_policy_specificity_and_allow_precedence():
    robots_txt = """
    User-agent: *
    Disallow: /

    User-agent: job-scraper-bot
    Allow: /jobs
    Disallow: /jobs/private
    """
    policy = RobotsPolicy.from_text(robots_txt, "job-scraper-bot/0.1")
    assert policy.is_allowed("https://example.com/jobs") is True
    assert policy.is_allowed("https://example.com/jobs/private/123") is False
    with pytest.raises(ScraperError, match="robots.txt disallows"):
        policy.ensure_allowed("https://example.com/jobs/private/123")


def test_ensure_same_site_allows_www_and_rejects_external():
    ensure_same_site("https://www.example.com", "https://example.com/jobs/1")
    with pytest.raises(ScraperError, match="outside the configured site"):
        ensure_same_site("https://example.com", "https://evil.example.org/jobs/1")
    with pytest.raises(ScraperError, match="outside the configured site"):
        ensure_same_site("https://example.com", "javascript:alert(1)")


def test_base_scraper_validates_config_and_stops_on_pagination_loop(monkeypatch):
    monkeypatch.setattr("extract.utils.rate_limit.sleep", lambda _: None)
    cfg = {
        "enabled": True,
        "base_url": "https://example.com",
        "search_url": "https://example.com/jobs",
        "max_pages": 5,
        "rate_limit": 60,
        "selectors": {"job_card": "div.card"},
    }

    def fake_fetch(url, **kwargs):
        if url.endswith("robots.txt"):
            return "User-agent: *\nAllow: /\n"
        return "<html></html>"

    scraper = _DummyScraper(site_config=cfg, fetch_fn=fake_fetch)
    jobs = scraper.scrape(pages=4)

    assert len(jobs) == 2
    assert scraper.last_metrics is not None
    assert scraper.last_metrics.pages_fetched == 2
    assert scraper.last_metrics.stopped_reason == "pagination_loop"


def test_base_scraper_rejects_missing_selectors():
    cfg = {
        "enabled": True,
        "base_url": "https://example.com",
        "search_url": "https://example.com/jobs",
        "selectors": {},
    }
    with pytest.raises(ScraperError, match="missing selectors"):
        _DummyScraper(site_config=cfg)


def test_registry_discovers_drjobs_and_rejects_unknown():
    registered = list_registered_scrapers()
    assert "drjobs" in registered
    cls = get_scraper_class("drjobs")
    assert cls.site_name == "drjobs"

    scraper = create_scraper(
        "drjobs",
        site_config={
            "enabled": True,
            "base_url": "https://drjobs.ae",
            "search_url": "https://drjobs.ae/jobs",
            "selectors": {
                "job_card": "div.card",
                "job_link": "a",
                "title": "h2",
                "company": "p",
                "description": "p.desc",
            },
        },
    )
    assert isinstance(scraper, BaseScraper)

    with pytest.raises(ScraperError, match="No scraper is implemented"):
        get_scraper_class("nonexistent_board")
