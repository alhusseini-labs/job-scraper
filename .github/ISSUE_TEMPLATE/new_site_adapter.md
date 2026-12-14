---
name: New Job-Board Site Adapter
about: Propose or implement a compliant scraper adapter for a new MENA job board
title: "[Adapter] Add <site_name> scraper"
labels: ["enhancement", "adapter", "help wanted"]
assignees: ""
---

## Target Job Board
- **Site name / key:** (e.g. `wuzzuf`)
- **Base URL:** (e.g. `https://wuzzuf.net`)
- **Region focus:** (e.g. Egypt / GCC / Pan-MENA)
- **Fetch mode:** `http` | `api` | `browser` (Playwright)

## Compliance & Feasibility Checklist
- [ ] Reviewed `robots.txt` for public listing pages (no disallowed paths fetched)
- [ ] Reviewed site Terms of Service for automated public listing access
- [ ] Does **not** require login, paywall bypass, or CAPTCHA solving
- [ ] Conservative `rate_limit` (requests/minute) chosen

## Implementation Definition of Done
- [ ] Subclass `BaseScraper` and decorate with `@register_scraper("<site>")`
- [ ] Register module in `extract/registry.py` (`_BUILTIN_ADAPTER_MODULES`)
- [ ] Add validated entry in `configs/sites.yml`
- [ ] Add anonymized HTML/JSON fixture under `tests/fixtures/<site>/`
- [ ] Add unit tests covering pagination, empty pages, and invalid cards
- [ ] Update `docs/site_compliance_matrix.md`
