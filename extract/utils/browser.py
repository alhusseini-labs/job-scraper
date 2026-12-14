"""Optional Playwright browser fetcher for JavaScript-rendered job boards.

Install with: `pip install -e ".[browser]" && playwright install chromium`
"""

from __future__ import annotations

import logging
from typing import Optional

from core.exceptions import NetworkError, ScraperError
from extract.utils.fetch import DEFAULT_HEADERS
from extract.utils.rate_limit import RateLimiter

logger = logging.getLogger(__name__)


class BrowserFetcher:
    """Polite headless Chromium fetcher backed by Playwright (optional extra)."""

    def __init__(
        self,
        *,
        user_agent: str = DEFAULT_HEADERS["User-Agent"],
        headless: bool = True,
        wait_until: str = "networkidle",
    ) -> None:
        self.user_agent = user_agent
        self.headless = headless
        self.wait_until = wait_until

    def fetch(
        self,
        url: str,
        *,
        retries: int = 2,
        timeout: float = 45.0,
        rate_limiter: Optional[RateLimiter] = None,
    ) -> str:
        """Render a URL in headless Chromium and return its HTML content."""
        try:
            from playwright.sync_api import Error as PlaywrightError, sync_playwright
        except ImportError as exc:
            raise ScraperError(
                "Playwright is required for fetch_mode='browser'. "
                'Install it with: pip install -e ".[browser]" && playwright install chromium'
            ) from exc

        if retries < 1:
            raise ValueError("retries must be at least 1")

        last_exc: Optional[Exception] = None
        for attempt in range(retries):
            if rate_limiter is not None:
                rate_limiter.wait()
            try:
                with sync_playwright() as p:
                    browser = p.chromium.launch(headless=self.headless)
                    try:
                        context = browser.new_context(user_agent=self.user_agent)
                        page = context.new_page()
                        response = page.goto(
                            url,
                            wait_until=self.wait_until,
                            timeout=int(timeout * 1000),
                        )
                        if response is not None and response.status >= 400:
                            raise NetworkError(
                                f"Browser fetch failed for {url} with HTTP {response.status}"
                            )
                        return page.content()
                    finally:
                        browser.close()
            except NetworkError:
                raise
            except PlaywrightError as exc:
                last_exc = exc
                logger.warning(
                    "Browser fetch attempt %s/%s failed for %s: %s",
                    attempt + 1,
                    retries,
                    url,
                    exc,
                )

        raise NetworkError(f"Browser fetch failed for {url} after {retries} attempt(s): {last_exc}")
