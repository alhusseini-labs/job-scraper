# Security Policy

## Reporting a Vulnerability

If you discover a security issue (such as credential leakage, SSRF/host-boundary bypass in a scraper, or dependency vulnerability), please **do not** open a public issue.

Instead, report it privately via GitHub Security Advisories or email the maintainer directly (`husseiniahmed2015@gmail.com`). We aim to acknowledge reports within 72 hours.

## Security & Responsible Scraping Principles

- Never commit `.env` files, database passwords, API keys, or webhook URLs.
- All scrapers must inherit from `BaseScraper`, enforce `RobotsPolicy` (`robots.txt`), and enforce `ensure_same_site` host guards.
- Personal email addresses and phone numbers in job descriptions are scrubbed during transformation (`transform.text_normalization.scrub_pii`) before persistence.
- Do not submit adapters that bypass authentication walls, paywalls, or anti-bot challenges (e.g., CAPTCHAs).
