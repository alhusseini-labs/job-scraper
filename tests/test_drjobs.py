import json
from pathlib import Path

from click.testing import CliRunner
import pytest

from core.exceptions import ScraperError
from core.models import JobListing
import extract.drjobs as drjobs_module
import job_scraper.cli as cli_module

FIXTURE_DIR = Path(__file__).parent / "fixtures" / "drjobs"

SITE_CONFIG = {
    "enabled": True,
    "base_url": "https://drjobs.ae",
    "search_url": "https://drjobs.ae/jobs",
    "rate_limit": 10,
    "max_pages": 5,
    "timeout": 12,
    "max_retries": 2,
    "selectors": {
        "job_card": "div.card-item.job-card",
        "job_link": "a.job-card-stretched-link",
        "title": "h2.job-name",
        "company": "p.company-name",
        "location": "div.location",
        "description": "p.job-desc-attr",
        "posted_date": "div.posted-date",
        "job_type": "span.job-type",
    },
}

ROBOTS = """User-agent: *
Allow: /
Disallow: /private
"""

LISTING_PAGE = (FIXTURE_DIR / "listing_page.html").read_text(encoding="utf-8")


class _StubScraper:
    def __init__(self, jobs):
        self._jobs = jobs

    def scrape(self, pages=1):
        return self._jobs


def test_scrape_jobs_extracts_valid_listings_and_follows_next_page(monkeypatch):
    responses = {
        "https://drjobs.ae/robots.txt": ROBOTS,
        "https://drjobs.ae/jobs": LISTING_PAGE,
        "https://drjobs.ae/jobs?page=2": "<html><body>No more cards</body></html>",
    }
    fetched_urls = []

    def fake_fetch(url, **kwargs):
        fetched_urls.append(url)
        return responses[url]

    monkeypatch.setattr(drjobs_module, "fetch", fake_fetch)
    monkeypatch.setattr("extract.utils.rate_limit.sleep", lambda _: None)

    jobs = drjobs_module.scrape_jobs(pages=2, site_config=SITE_CONFIG)

    assert len(jobs) == 1
    job = jobs[0]
    assert job.job_id == "drjobs_MXMASCN201FDO8L"
    assert job.source == "drjobs"
    assert job.title == "Data Engineer"
    assert job.company == "Example Co"
    assert job.location == "Dubai - UAE"
    assert job.job_type == "full_time"
    assert job.posted_date is not None
    assert job.content_hash is not None and len(job.content_hash) == 64
    assert job.description == "Overview Build data systems."
    assert fetched_urls == [
        "https://drjobs.ae/robots.txt",
        "https://drjobs.ae/jobs",
        "https://drjobs.ae/jobs?page=2",
    ]


def test_scrape_jobs_refuses_robots_disallowed_pagination(monkeypatch):
    responses = {
        "https://drjobs.ae/robots.txt": "User-agent: *\nAllow: /\nDisallow: /blocked\n",
        "https://drjobs.ae/jobs": LISTING_PAGE.replace(
            "https://drjobs.ae/jobs?page=2", "https://drjobs.ae/blocked"
        ),
    }

    def fake_fetch(url, **kwargs):
        return responses[url]

    monkeypatch.setattr(drjobs_module, "fetch", fake_fetch)

    with pytest.raises(ScraperError, match="robots.txt disallows"):
        drjobs_module.scrape_jobs(pages=2, site_config=SITE_CONFIG)


def test_scrape_jobs_honors_query_rules_in_robots_txt(monkeypatch):
    responses = {
        "https://drjobs.ae/robots.txt": (
            "User-agent: *\nAllow: /\n\n# query rules\n" "Disallow: /*?refineParams=*\n"
        ),
        "https://drjobs.ae/jobs": LISTING_PAGE.replace(
            "https://drjobs.ae/jobs?page=2",
            "https://drjobs.ae/jobs?refineParams=private",
        ),
    }

    def fake_fetch(url, **kwargs):
        return responses[url]

    monkeypatch.setattr(drjobs_module, "fetch", fake_fetch)

    with pytest.raises(ScraperError, match="robots.txt disallows"):
        drjobs_module.scrape_jobs(pages=2, site_config=SITE_CONFIG)


def test_scrape_jobs_rejects_page_count_over_configured_limit():
    with pytest.raises(ValueError, match="configured maximum"):
        drjobs_module.scrape_jobs(pages=6, site_config=SITE_CONFIG)


def test_cli_saves_scraped_jobs_as_jsonl_and_manifest(monkeypatch, tmp_path):
    job = JobListing(
        job_id="drjobs_MXMASCN201FDO8L",
        source="drjobs",
        source_url="https://drjobs.ae/jobs/data-engineer-MXMASCN201FDO8L",
        title="Data Engineer",
        company="Example Co",
        location="Dubai",
        description="Build data systems.",
    )
    monkeypatch.setattr(cli_module, "get_site_config", lambda _: SITE_CONFIG)
    monkeypatch.setattr(
        cli_module, "create_scraper", lambda site, site_config=None: _StubScraper([job])
    )
    output_path = tmp_path / "jobs.jsonl"

    result = CliRunner().invoke(
        cli_module.cli,
        ["scrape", "--site", "drjobs", "--output", str(output_path)],
    )

    assert result.exit_code == 0, result.output
    assert "Saved 1 job listings" in result.output
    saved_job = json.loads(output_path.read_text(encoding="utf-8"))
    assert saved_job["title"] == "Data Engineer"
    assert saved_job["location"] == "Dubai"

    manifest = json.loads(output_path.with_suffix(".manifest.json").read_text(encoding="utf-8"))
    assert manifest["site"] == "drjobs"
    assert manifest["jobs_extracted"] == 1


def test_cli_does_not_report_success_for_empty_scrape(monkeypatch):
    monkeypatch.setattr(cli_module, "get_site_config", lambda _: SITE_CONFIG)
    monkeypatch.setattr(
        cli_module, "create_scraper", lambda site, site_config=None: _StubScraper([])
    )

    result = CliRunner().invoke(cli_module.cli, ["scrape", "--site", "drjobs"])

    assert result.exit_code != 0
    assert "No valid job listings" in result.output


def test_cli_sites_command_lists_drjobs():
    result = CliRunner().invoke(cli_module.cli, ["sites"])
    assert result.exit_code == 0, result.output
    assert "drjobs" in result.output
    assert "registered" in result.output
