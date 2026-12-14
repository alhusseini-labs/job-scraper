# Site Feasibility & Compliance Matrix

Every adapter in `job-scraper` must respect the target site's `robots.txt`, enforce conservative rate limiting, and never bypass authentication walls, paywalls, or anti-bot challenges (e.g., CAPTCHAs).

| Site Key | Region Focus | Fetch Mode | Adapter Status | Enabled in `sites.yml` | Compliance / Notes |
| :--- | :--- | :--- | :--- | :---: | :--- |
| `drjobs` | UAE / MENA | `http` | Implemented (listing cards) | `true` | `robots.txt` + same-site enforced in `extract/drjobs.py`. Phase 1 will move policy to `BaseScraper` and add optional detail-page fields. |
| `wuzzuf` | Egypt / MENA | `http` | Planned (Wave 1) | `false` | Verify public listing `robots.txt` & ToS before enabling. |
| `bayt` | Pan-MENA | `api` | Planned (Wave 1) | `false` | Evaluate public structured endpoints & ToS before enabling. |
| `naukrigulf` | GCC / UAE | `http` | Planned (Wave 1) | `false` | Verify `robots.txt` & rate-limit sensitivity before enabling. |
| `gulftalent` | GCC | `browser` | Planned (Wave 2) | `false` | JS-rendered; requires optional `playwright` extra (`job-scraper[browser]`). |
| `laimoon` | UAE / MENA | `http` | Planned (Wave 2) | `false` | Pending `robots.txt` & ToS audit. |
| `tanqeeb` | Pan-MENA | `http` | Planned (Wave 2) | `false` | Pending `robots.txt` & ToS audit. |
| `akhtaboot` | Levant / MENA | `http` | Planned (Wave 2) | `false` | Pending `robots.txt` & ToS audit. |
