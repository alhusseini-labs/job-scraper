# How to Add a New Site Adapter

Every job-board adapter in `job-scraper` inherits from `BaseScraper` (`extract/base.py`), which automatically enforces `robots.txt`, same-site host boundaries, rate limiting, retries, and pagination loop protection.

## Step-by-Step

1. **Check Compliance First**
   - Inspect `<base_url>/robots.txt` and Terms of Service.
   - Only scrape publicly accessible pages permitted by `robots.txt`. Never bypass logins or CAPTCHAs.

2. **Add Site Configuration (`configs/sites.yml`)**
   ```yaml
   mysite:
     enabled: true
     base_url: "https://example.com"
     search_url: "https://example.com/jobs"
     fetch_mode: "http" # or "api" | "browser"
     rate_limit: 10     # requests per minute
     max_pages: 30
     timeout: 30
     max_retries: 3
     requires_auth: false
     selectors:
       job_card: "div.job-card"
       job_link: "a.job-link"
       title: "h2.title"
       company: "span.company"
       description: "p.summary"
   ```

3. **Implement the Adapter (`extract/mysite.py`)**
   - Start from `extract/example_site.py`.
   - Subclass `BaseScraper`, set `site_name` and `required_selectors`, decorate with `@register_scraper("mysite")`, and implement `parse_listing_page(html, page_url, page_number) -> tuple[list[JobListing], Optional[str]]`.

4. **Register the Module (`extract/registry.py`)**
   - Add `"extract.mysite"` to `_BUILTIN_ADAPTER_MODULES`.

5. **Add Anonymized Fixture & Tests**
   - Save a small anonymized sample page under `tests/fixtures/mysite/listing_page.html`.
   - Add `tests/test_mysite.py` verifying parsing, pagination, empty pages, and `robots.txt` refusal.

6. **Verify Locally**
   ```bash
   flake8 extract/ transform/ load/ pipeline/ core/ job_scraper/ cli.py tests/ --max-line-length=100 --extend-ignore=E203,W503
   pytest tests/ -v
   ```
