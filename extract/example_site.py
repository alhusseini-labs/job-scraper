"""
Template scraper adapter.

Copy this file to `extract/<site>.py`, register it with `@register_scraper("<site>")`,
and add `<site>` to `extract/registry.py` (`_BUILTIN_ADAPTER_MODULES`) and `configs/sites.yml`.
"""

from __future__ import annotations

from typing import ClassVar, Optional, Tuple

from core.models import JobListing
from extract.base import BaseScraper


class ExampleSiteScraper(BaseScraper):
    """Minimal template adapter demonstrating the BaseScraper contract."""

    site_name: ClassVar[str] = "example_site"
    required_selectors: ClassVar[Tuple[str, ...]] = ("job_card", "title", "company")

    def parse_listing_page(
        self,
        html: str,
        page_url: str,
        page_number: int,
    ) -> tuple[list[JobListing], Optional[str]]:
        """Parse a single listing page into validated JobListing objects."""
        return [], None
