import pytest
import requests

from core.exceptions import NetworkError
from extract.utils import fetch as fetch_module
from extract.utils.rate_limit import RateLimiter


def test_fetch_uses_timeout_and_returns_response_text(monkeypatch):
    class Response:
        text = "<html>jobs</html>"

        def raise_for_status(self):
            return None

    calls = []

    def fake_get(url, **kwargs):
        calls.append((url, kwargs))
        return Response()

    monkeypatch.setattr(fetch_module.requests, "get", fake_get)

    result = fetch_module.fetch("https://example.test/jobs", timeout=7)

    assert result == "<html>jobs</html>"
    assert calls[0][1]["timeout"] == 7
    assert calls[0][1]["headers"] == fetch_module.DEFAULT_HEADERS


def test_fetch_retries_transient_errors(monkeypatch):
    class Response:
        text = "ok"

        def raise_for_status(self):
            return None

    responses = iter([requests.Timeout("temporary"), Response()])
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        response = next(responses)
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr(fetch_module.requests, "get", fake_get)
    monkeypatch.setattr(fetch_module, "sleep", lambda _: None)

    assert fetch_module.fetch("https://example.test/jobs", retries=2) == "ok"
    assert len(calls) == 2


def test_fetch_does_not_retry_forbidden_response(monkeypatch):
    response = requests.Response()
    response.status_code = 403
    error = requests.HTTPError("403 Forbidden", response=response)
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        raise error

    monkeypatch.setattr(fetch_module.requests, "get", fake_get)

    with pytest.raises(NetworkError, match="403 Forbidden"):
        fetch_module.fetch("https://example.test/jobs", retries=3)

    assert len(calls) == 1


def test_fetch_paces_each_attempt(monkeypatch):
    class Response:
        text = "ok"

        def raise_for_status(self):
            return None

    limiter = RateLimiter(10)
    waits = []
    monkeypatch.setattr(limiter, "wait", lambda: waits.append(True))
    monkeypatch.setattr(fetch_module.requests, "get", lambda *args, **kwargs: Response())

    fetch_module.fetch("https://example.test/jobs", retries=1, rate_limiter=limiter)

    assert waits == [True]


def test_rate_limiter_waits_between_requests(monkeypatch):
    import extract.utils.rate_limit as rate_limit_module

    current_time = [0.0]
    sleep_durations = []

    def fake_sleep(duration):
        sleep_durations.append(duration)
        current_time[0] += duration

    monkeypatch.setattr(rate_limit_module, "monotonic", lambda: current_time[0])
    monkeypatch.setattr(rate_limit_module, "sleep", fake_sleep)

    limiter = RateLimiter(10)
    limiter.wait()
    limiter.wait()

    assert sleep_durations == [6.0]


def test_fetch_rejects_invalid_retry_configuration():
    with pytest.raises(ValueError, match="retries"):
        fetch_module.fetch("https://example.test/jobs", retries=0)
