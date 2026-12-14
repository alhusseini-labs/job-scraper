"""Reusable base class for polite, robots.txt-compliant job board scrapers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
import logging
from typing import Any, Callable, ClassVar, Mapping, Optional, Tuple

from core.config import get_site_config
from core.exceptions import ScraperError
from core.models import JobListing
from extract.utils.fetch import DEFAULT_HEADERS, fetch
from extract.utils.rate_limit import RateLimiter
from extract.utils.robots import RobotsPolicy, ensure_same_site, robots_txt_url

logger = logging.getLogger(__name__)

FetchCallable = Callable[..., str]


@dataclass
class ScrapeMetrics:
    """Per-run extraction telemetry emitted by BaseScraper."""

    site: str
    pages_requested: int = 0
    pages_fetched: int = 0
    jobs_extracted: int = 0
    stopped_reason: str = "completed"


class BaseScraper(ABC):
    """Template-method base class for all job-board adapters."""

    site_name: ClassVar[str] = ""
    required_selectors: ClassVar[Tuple[str, ...]] = ()

    def __init__(
        self,
        site_config: Optional[Mapping[str, Any]] = None,
        *,
        fetch_fn: Optional[FetchCallable] = None,
    ) -> None:
        if not self.site_name:
            raise ScraperError(f"{type(self).__name__} must define a non-empty site_name")

        config = site_config if site_config is not None else get_site_config(self.site_name)
        if not config.get("enabled", True):
            raise ScraperError(f"Site '{self.site_name}' is disabled in site configuration")

        missing_values = [name for name in ("search_url", "base_url") if not config.get(name)]
        if missing_values:
            raise ScraperError(
                f"{self.site_name} configuration is missing values: " + ", ".join(missing_values)
            )

        selectors = config.get("selectors", {})
        if not isinstance(selectors, Mapping):
            raise ScraperError(f"{self.site_name} selectors configuration must be a mapping")

        missing_selectors = [name for name in self.required_selectors if not selectors.get(name)]
        if missing_selectors:
            raise ScraperError(
                f"{self.site_name} configuration is missing selectors: "
                + ", ".join(missing_selectors)
            )

        self.config: Mapping[str, Any] = config
        self.base_url: str = str(config["base_url"])
        self.search_url: str = str(config["search_url"])
        self.max_pages: int = int(config.get("max_pages", 1))
        self.timeout: float = float(config.get("timeout", 30))
        self.retries: int = int(config.get("max_retries", 3))
        self.rate_limiter = RateLimiter(int(config.get("rate_limit", 10)))
        self.selectors: Mapping[str, str] = selectors
        self.user_agent: str = str(config.get("user_agent", DEFAULT_HEADERS["User-Agent"]))
        self._fetch_fn: FetchCallable = fetch_fn if fetch_fn is not None else fetch
        self.last_metrics: Optional[ScrapeMetrics] = None

    def fetch_url(self, url: str) -> str:
        """Fetch a single URL using configured retries, timeout, and rate limiting."""
        return self._fetch_fn(
            url,
            retries=self.retries,
            timeout=self.timeout,
            rate_limiter=self.rate_limiter,
        )

    def load_robots_policy(self) -> RobotsPolicy:
        """Fetch and parse the site's robots.txt policy."""
        robots_url = robots_txt_url(self.base_url)
        robots_text = self.fetch_url(robots_url)
        return RobotsPolicy.from_text(robots_text, self.user_agent)

    def scrape(self, pages: int = 1) -> list[JobListing]:
        """Scrape up to `pages` listing pages while enforcing robots.txt and same-site guards."""
        if pages < 1:
            raise ValueError("pages must be at least 1")
        if pages > self.max_pages:
            raise ValueError(f"pages cannot exceed the configured maximum of {self.max_pages}")

        metrics = ScrapeMetrics(site=self.site_name, pages_requested=pages)
        robots_policy = self.load_robots_policy()

        jobs: list[JobListing] = []
        seen_urls: set[str] = set()
        current_url: Optional[str] = self.search_url

        for page_number in range(1, pages + 1):
            if current_url is None:
                metrics.stopped_reason = "no_next_page"
                break
            if current_url in seen_urls:
                logger.warning(
                    "%s pagination repeated %s; stopping",
                    self.site_name,
                    current_url,
                )
                metrics.stopped_reason = "pagination_loop"
                break

            seen_urls.add(current_url)
            ensure_same_site(self.base_url, current_url)
            robots_policy.ensure_allowed(current_url)

            html = self.fetch_url(current_url)
            metrics.pages_fetched += 1

            page_jobs, next_url = self.parse_listing_page(html, current_url, page_number)
            if not page_jobs and next_url is None:
                metrics.stopped_reason = "empty_page"
                break

            jobs.extend(page_jobs)
            current_url = next_url
            if current_url is None:
                metrics.stopped_reason = "no_next_page"
                break

        metrics.jobs_extracted = len(jobs)
        self.last_metrics = metrics
        logger.info(
            "Scraped %s %s listings across %s/%s page(s) (%s)",
            len(jobs),
            self.site_name,
            metrics.pages_fetched,
            pages,
            metrics.stopped_reason,
        )
        return jobs

    @abstractmethod
    def parse_listing_page(
        self,
        html: str,
        page_url: str,
        page_number: int,
    ) -> tuple[list[JobListing], Optional[str]]:
        """Parse one listing page into validated JobListing objects and an optional next URL."""
