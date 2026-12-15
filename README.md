# MENA Job Intelligence — Job Scraper ETL & Web Platform

**A production-ready, modular Python ETL pipeline, REST API, and interactive Web Dashboard for Middle East (MENA) job boards.**

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/FastAPI-REST%20API%20%2B%20Web%20UI-009688?logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/PostgreSQL-16%20%7C%20SQLite-4169E1?logo=postgresql&logoColor=white" alt="PostgreSQL 16" />
  <img src="https://img.shields.io/badge/Prefect-Orchestration-024DFD" alt="Prefect" />
  <img src="https://img.shields.io/badge/Playwright-Optional%20Browser-2EAD33" alt="Playwright" />
  <img src="https://img.shields.io/github/actions/workflow/status/alhusseini-labs/job-scraper/python-ci.yml?branch=main" alt="CI Status" />
  <img src="https://img.shields.io/badge/License-MIT-blue" alt="MIT License" />
</p>

<p align="center">
  <a href="https://render.com/deploy?repo=https://github.com/alhusseini-labs/job-scraper">
    <img src="https://render.com/images/deploy-to-render-button.svg" alt="Deploy to Render" />
  </a>
</p>

---

## Overview

**MENA Job Intelligence** collects, normalizes, enriches, deduplicates, and serves job listings from Middle East job boards through a clean **Extract → Transform → Load → Serve** architecture:

- **Polite, Compliant Extraction:** Shared `BaseScraper` with RFC-aligned `RobotsPolicy` (`robots.txt`), same-site host guards, rate limiting, bounded retries with exponential backoff, dynamic `@register_scraper` discovery, and optional Playwright `BrowserFetcher` for JavaScript-rendered sites.
- **Bilingual MENA Transformation (Arabic & English):** HTML/Markdown cleanup, Eastern Arabic numeral conversion (`٠-٩` → `0-9`), Arabic character normalization, email/phone PII scrubbing, rule-driven extractors (`configs/rules/`) for **salary** (`AED`, `SAR`, `EGP`, `KWD`, `QAR`, `OMR`, `BHD`, `JOD`, `USD`, `EUR`), **seniority & years of experience**, **MENA locations & remote/hybrid detection**, and **canonical tech skills**, plus exact + cross-board deduplication and JSONL quarantine.
- **Idempotent Relational & Columnar Storage:** SQLAlchemy 2.0 ORM (`companies`, `jobs`, `job_skills`, `pipeline_runs`) supporting **PostgreSQL 16** (production) and **SQLite** (local/tests), **Alembic** migrations, job lifecycle tracking (`first_seen_at`, `last_seen_at`, `is_active`), and **CSV / date-partitioned Parquet** exports.
- **FastAPI REST API & Built-in Web Dashboard:** Interactive dark/light SPA dashboard featuring **Job Explorer** (search, filter, slide-over job details), **MENA Market Analytics** (top skills, country/seniority breakdown, salary benchmarks), and **Pipeline Control Center** (trigger background ETL runs, monitor site health & run history), plus Swagger docs at `/docs`.
- **Production Operations:** `PipelineRunner` with per-site failure isolation (`success`/`partial`/`failed`), **Prefect 3** flows, webhook drift/failure alerts, multi-stage `Dockerfile`, `docker-compose.yml`, and one-click **Render / Railway** cloud deploys.

---

## Architecture

```mermaid
flowchart LR
    A["configs/sites.yml & rules/"] --> B["Extract (BaseScraper + RobotsPolicy + Registry)"]
    B --> C["data/raw/ (Partitioned JSONL + Manifest)"]
    C --> D["Transform (Arabic/EN NLP, Extractors, PII Scrub, Dedup, Quarantine)"]
    D --> E["Load (PostgreSQL 16 / SQLite via SQLAlchemy + Alembic)"]
    D --> F["Exports (Partitioned Parquet + CSV)"]
    E --> G["FastAPI REST API + Web Dashboard (:8000)"]
    H["Prefect / CLI / Web Trigger"] --> B
    H --> I["Drift & Failure Webhook Alerts"]
```

---

## Project Structure

```text
job-scraper/
├── api/                        # FastAPI REST API + built-in Web Dashboard SPA
│   ├── app.py                  # Endpoints (/api/jobs, /api/analytics, /api/pipeline/run, /)
│   ├── repository.py           # SQLAlchemy search & analytics query layer
│   ├── schemas.py              # Pydantic API request/response models
│   ├── demo_seed.py            # Optional bilingual demo dataset seeder
│   └── static/                 # index.html, styles.css, app.js
├── configs/
│   ├── sites.yml               # Validated per-site scraper configs
│   └── rules/                  # salary.yml, seniority.yml, locations.yml, skills.yml
├── core/                       # Pydantic v2 models, ConfigLoader, exceptions, helpers
├── extract/
│   ├── base.py                 # BaseScraper template class + ScrapeMetrics
│   ├── registry.py             # @register_scraper & dynamic adapter discovery
│   ├── drjobs.py               # Reference Dr.Job UAE adapter
│   ├── example_site.py         # Starter template for new site adapters
│   └── utils/                  # fetch.py, robots.py, rate_limit.py, browser.py, logger.py
├── transform/
│   ├── pipeline.py             # TransformPipeline + JSONL quarantine
│   ├── dedup.py                # Exact + cross-board deduplication & content hashing
│   ├── text_normalization/     # Arabic/English cleanup, language detection, PII scrubber
│   └── extractors/             # salary.py, seniority.py, location.py, skills.py
├── load/                       # SQLAlchemy 2.0 ORM, idempotent upserts, CSV/Parquet exporters
├── migrations/                 # Alembic migrations (0001_initial_schema.py)
├── pipeline/                   # PipelineRunner, Prefect flows, webhook drift alerts
├── job_scraper/cli.py          # Click CLI (web, pipeline, scrape, transform, load, status, sites)
├── docs/                       # ADRs, compliance matrix, adapter contributor guide
├── tests/                      # 73 unit & integration tests + HTML fixtures
├── Dockerfile                  # Multi-stage slim Python + optional Playwright browser stage
├── docker-compose.yml          # PostgreSQL 16 + Prefect 3 + Alembic + scraper + web
├── render.yaml                 # One-click Render Blueprint
└── railway.json                # Railway Docker deployment config
```

---

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/alhusseini-labs/job-scraper.git
cd job-scraper
```

### 2. Create and activate a virtual environment

```bash
python -m venv .venv
source .venv/bin/activate        # macOS / Linux
.venv\Scripts\Activate.ps1       # Windows PowerShell
```

### 3. Install dependencies

```bash
pip install -e ".[dev]"
```

Optional extras:

```bash
# Playwright browser support for JavaScript-rendered sites (fetch_mode: browser)
pip install -e ".[browser]"
playwright install chromium

# Prefect 3 orchestration support
pip install -e ".[orchestration]"
```

---

## Quick Start

### Launch the Web Dashboard & REST API

```bash
python cli.py web
```

- **Web Dashboard:** `http://127.0.0.1:8000`
- **Interactive API Docs (Swagger):** `http://127.0.0.1:8000/docs`

> Tip: Set `JOB_SCRAPER_SEED_DEMO=true` before starting `python cli.py web` to auto-seed 5 bilingual MENA sample listings into an empty local database.

### Run the ETL Pipeline via CLI

```bash
# View registered & enabled job-board adapters
job-scraper sites

# Run full Extract -> Transform -> Load (with CSV export)
job-scraper pipeline --all --pages 1 --export-csv

# Check active jobs and run history
job-scraper status
```

Run individual stages independently:

```bash
python cli.py scrape --site drjobs --pages 2 --output data/raw/drjobs.jsonl
python cli.py transform --input data/raw/drjobs.jsonl --output data/intermediate/drjobs_clean.jsonl
python cli.py load --input data/intermediate/drjobs_clean.jsonl --target db
```

### Run the Full Production Stack with Docker Compose

```bash
cp .env.example .env
docker compose up --build
```

- **Web Dashboard & API:** `http://localhost:8000`
- **Prefect 3 UI:** `http://localhost:4200`
- **PostgreSQL 16:** `localhost:5432`

### One-Click Cloud Deploy (Render / Railway)

- **Render:** Click the **Deploy to Render** button above (reads [render.yaml](render.yaml), binds `$PORT`, checks `/api/health`, and starts with a clean database ready for real scrapes from **Pipeline Control**).
- **Railway:** Connect the repo directly — Railway detects [railway.json](railway.json) and [Dockerfile](Dockerfile).

---

## Supported Job Boards & Responsible Scraping

All scrapers enforce `robots.txt` and same-site boundaries and never bypass authentication walls, paywalls, or anti-bot challenges.

| Site Key | Region | Fetch Mode | Status |
| :--- | :--- | :--- | :--- |
| `drjobs` | UAE / MENA | `http` | Active (reference adapter) |
| `wuzzuf` | Egypt / MENA | `http` | Planned (Wave 1) |
| `bayt` | Pan-MENA | `api` | Planned (Wave 1) |
| `naukrigulf` | GCC / UAE | `http` | Planned (Wave 1) |
| `gulftalent` | GCC | `browser` | Planned (Wave 2) |
| `laimoon`, `tanqeeb`, `akhtaboot` | MENA | `http` | Planned (Wave 2) |

See [docs/site_compliance_matrix.md](docs/site_compliance_matrix.md) for compliance status and [docs/adding_a_site_adapter.md](docs/adding_a_site_adapter.md) for adding a new board.

---

## Testing & Code Quality

```bash
# Run full test suite with coverage
pytest tests/ -v --cov=api --cov=core --cov=extract --cov=transform --cov=load --cov=pipeline --cov=job_scraper

# Lint & format checks
flake8 api/ extract/ transform/ load/ pipeline/ core/ job_scraper/ cli.py tests/ --max-line-length=100 --extend-ignore=E203,W503
black --check api/ extract/ transform/ load/ pipeline/ core/ job_scraper/ cli.py
mypy api/ extract/ transform/ load/ pipeline/ core/ job_scraper/ cli.py --ignore-missing-imports
```

---

## Documentation

- [Architecture Decision Record — Production Stack](docs/adr/0001-production-stack.md)
- [How to Add a New Site Adapter](docs/adding_a_site_adapter.md)
- [Site Feasibility & Compliance Matrix](docs/site_compliance_matrix.md)
- [Contributing Guide](CONTRIBUTING.md) · [Security Policy](SECURITY.md) · [Changelog](CHANGELOG.md)

---

## License

MIT License — see [LICENSE](LICENSE).
