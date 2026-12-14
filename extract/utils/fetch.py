"""HTTP fetching with bounded retries, timeouts, and optional request pacing."""

import logging
from time import sleep
from typing import Mapping, Optional

import requests

from core.exceptions import NetworkError
from extract.utils.rate_limit import RateLimiter

logger = logging.getLogger(__name__)

DEFAULT_HEADERS = {
    "User-Agent": "job-scraper-bot/0.1 (+https://github.com/alhusseini-labs/job-scraper)"
}


def fetch(
    url: str,
    headers: Optional[Mapping[str, str]] = None,
    retries: int = 3,
    delay: float = 1.0,
    timeout: float = 30.0,
    rate_limiter: Optional[RateLimiter] = None,
) -> str:
    """Fetch a URL, retry transient failures, and raise on unsuccessful requests.

    ``retries`` is the maximum number of attempts. Non-transient HTTP errors,
    including 403, are surfaced immediately rather than retried.
    """
    if retries < 1:
        raise ValueError("retries must be at least 1")
    if delay < 0:
        raise ValueError("delay cannot be negative")
    if timeout <= 0:
        raise ValueError("timeout must be positive")

    request_headers = dict(headers) if headers is not None else DEFAULT_HEADERS

    for attempt in range(retries):
        if rate_limiter is not None:
            rate_limiter.wait()

        try:
            response = requests.get(url, headers=request_headers, timeout=timeout)
            response.raise_for_status()
            return response.text
        except requests.RequestException as exc:
            err_response = getattr(exc, "response", None)
            status_code = err_response.status_code if err_response is not None else None
            transient_status = status_code is None or status_code == 429 or status_code >= 500
            if not transient_status or attempt == retries - 1:
                raise NetworkError(
                    f"Unable to fetch {url} after {attempt + 1} attempt(s): {exc}"
                ) from exc

            retry_delay = delay * (2**attempt)
            if err_response is not None:
                retry_after = err_response.headers.get("Retry-After")
                if retry_after:
                    try:
                        retry_delay = max(retry_delay, float(retry_after))
                    except ValueError:
                        logger.warning("Ignoring invalid Retry-After header for %s", url)

            logger.warning(
                "Fetch attempt %s/%s failed for %s; retrying in %.1f seconds: %s",
                attempt + 1,
                retries,
                url,
                retry_delay,
                exc,
            )
            sleep(retry_delay)

    raise NetworkError(f"Unable to fetch {url}")
