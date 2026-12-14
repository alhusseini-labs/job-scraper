"""Request pacing helpers for polite, sequential scraping."""

from time import monotonic, sleep


class RateLimiter:
    """Enforce a minimum interval between requests."""

    def __init__(self, requests_per_minute: int) -> None:
        if requests_per_minute < 1:
            raise ValueError("requests_per_minute must be at least 1")

        self._interval = 60.0 / requests_per_minute
        self._next_request_at = 0.0

    def wait(self) -> None:
        """Wait as needed before issuing the next request."""
        now = monotonic()
        wait_seconds = self._next_request_at - now
        if wait_seconds > 0:
            sleep(wait_seconds)

        self._next_request_at = monotonic() + self._interval
