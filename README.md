# 📦 Job Scraper Pipeline

**A modular, scalable ETL system for job scraping across Middle East job boards.**
Designed for Data Engineering & Python practice using real-world scraping and pipeline architecture.

---

<p align="center">

  <!-- Build badges -->

  <img src="https://img.shields.io/badge/Python-3.10%2B-blue" />
  <img src="https://img.shields.io/badge/Scraping-Polite%20%26%20Modular-green" />
  <img src="https://img.shields.io/badge/Database-SQLite-lightgrey" />
  <img src="https://img.shields.io/badge/ETL-Pipeline-orange" />
  <img src="https://img.shields.io/badge/Status-Under%20Active%20Development-yellow" />
  <img src="https://img.shields.io/github/actions/workflow/status/husseini2000/job-scraper/python-ci.yml?branch=main" alt="GitHub Actions" />

</p>

---

---

## 🔔 Current Status

- **Status:** Full end-to-end ETL pipeline implemented and containerized (PostgreSQL 16 + Alembic + Parquet/CSV + Prefect + optional Playwright).
- **Implemented:**
  - **Extract:** Shared `BaseScraper`, RFC-aligned `RobotsPolicy`, same-site URL guard, dynamic scraper registry, optional Playwright `BrowserFetcher`, and reference Dr.Job UAE adapter (`drjobs`).
  - **Transform:** Bilingual Arabic/English text normalization, Eastern Arabic numeral conversion, PII scrubbing, rule-driven salary/seniority/location/skill extractors (`configs/rules/`), cross-board deduplication, and JSONL quarantine.
  - **Load:** SQLAlchemy 2.0 ORM (`companies`, `jobs`, `job_skills`, `pipeline_runs`), idempotent upserts with lifecycle tracking (`first_seen_at`, `last_seen_at`, `is_active`), Alembic migrations, and CSV / date-partitioned Parquet exports.
  - **Web Dashboard & REST API:** FastAPI backend (`/api/jobs`, `/api/analytics`, `/api/sites`, `/api/runs`, `/api/pipeline/run`, Swagger `/docs`) with a built-in dark/light SPA dashboard featuring **Job Explorer**, **MENA Market Analytics**, and **Pipeline Control Center**.
  - **Orchestrate & Operate:** `PipelineRunner` with per-site failure isolation, full CLI (`web`, `pipeline`, `scrape`, `transform`, `load`, `status`, `sites`), Prefect flows, webhook drift/failure alerts, and Docker Compose production stack.
- **Supported site:** `drjobs` is active; additional MENA boards in `configs/sites.yml` are disabled until their adapters and ToS/robots.txt checks are completed (see [docs/site_compliance_matrix.md](docs/site_compliance_matrix.md) and [docs/adding_a_site_adapter.md](docs/adding_a_site_adapter.md)).
- **Responsible use:** All scrapers enforce `robots.txt` and same-site boundaries and never bypass logins or CAPTCHAs. Review site Terms of Service before use.

---

# 🚀 Overview

This project is an early-stage job scraper organized around an ETL architecture:

**Extract → Transform → Load → Automate**

Currently, the extraction stage supports public Dr.Job UAE listing pages. The other ETL stages and additional job-board adapters remain planned work.

---

# 📂 Project Structure

```
job-scraper/
├── cli.py
├── configs/sites.yml
├── core/
│   ├── config.py
│   ├── exceptions.py
│   ├── helpers.py
│   └── models.py
├── extract/
│   ├── drjobs.py
│   └── utils/
│       ├── fetch.py
│       ├── logger.py
│       └── rate_limit.py
├── job_scraper/cli.py
└── tests/
```

---

# 🛠 Installation

## 1️⃣ Clone the repo

```bash
git clone https://github.com/husseini2000/job-scraper.git
cd job-scraper
```

## 2️⃣ Create a virtual environment

```bash
python -m venv env
source env/bin/activate        # Mac/Linux
env\Scripts\activate           # Windows
```

## 3️⃣ Install dependencies

```bash
pip install -e ".[dev]"
```

For JavaScript-rendered sites (optional Playwright support):

```bash
pip install -e ".[browser]"
playwright install chromium
```

---

# ▶️ Quick Start

### **Launch the Web Dashboard & REST API**

```bash
python cli.py web
```

Open **http://127.0.0.1:8000** for the interactive **MENA Job Intelligence** dashboard (Job Explorer, MENA Analytics, and Pipeline Control Center) and **http://127.0.0.1:8000/docs** for Swagger API docs.

### **Run the full ETL pipeline locally**

```bash
# Inspect registered & enabled adapters
job-scraper sites

# Run Extract -> Transform -> Load (with CSV export)
job-scraper pipeline --all --pages 1 --export-csv

# Check active jobs and run history
job-scraper status
```

### **Run individual stages**

```bash
python cli.py scrape --site drjobs --pages 2 --output data/raw/drjobs.jsonl
python cli.py transform --input data/raw/drjobs.jsonl --output data/intermediate/drjobs_clean.jsonl
python cli.py load --input data/intermediate/drjobs_clean.jsonl --target db
```

### **One-Click Cloud Deploy (Render / Railway)**

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/alhusseini-labs/job-scraper)

- **Render:** Uses [render.yaml](render.yaml) (free Python web service, `/api/health` check, pre-seeded bilingual MENA demo dataset via `JOB_SCRAPER_SEED_DEMO=true`, and optional PostgreSQL via `JOB_SCRAPER_DATABASE_URL`).
- **Railway:** Uses [railway.json](railway.json) + [Dockerfile](Dockerfile) with automatic `$PORT` binding.

### **Run the production stack with Docker Compose (PostgreSQL 16 + Prefect + Alembic)**

```bash
cp .env.example .env
docker compose up --build
```

Web Dashboard will be available at `http://localhost:8000`, Prefect UI at `http://localhost:4200`, and PostgreSQL at `localhost:5432`. See [docs/adr/0001-production-stack.md](docs/adr/0001-production-stack.md) for architecture decisions.

---

# 🧪 Testing

```bash
pytest -q
```

---

# 🎯 Features

### ✅ First site adapter

Dr.Job UAE public job listings are currently supported. Additional configured sites are not implemented yet.

### ✅ Config-driven

Enable/disable sites or adjust rate limits in:

```
configs/sites.yml
```

### 🚧 Planned transform layer

Normalization, salary/seniority extraction, skill tagging, and duplicate removal are future work.

### 🚧 Planned load targets

CSV, SQLite, and Parquet output are not implemented yet; current output is JSONL.

### 🚧 Planned pipeline automation

The ETL runner and scheduler are not implemented yet.

---

# 🧭 Roadmap

This project is divided into phases to help build a strong, production-worthy pipeline.

---

## 🧱 **PHASE 0 — Foundation & Environment **

**Goal:** Prepare the project structure and development environment.

### Tasks

#### ✅ Project Structure: Organized, professional layout
#### ✅ Virtual Environments: Isolated dependencies
#### ✅ Dependency Management: requirements.txt
#### ✅ Automation: Makefile for common tasks
#### ✅ Version Control: .gitignore and git basics
#### ✅ Testing: pytest with coverage
#### ✅ Data Models: Pydantic for validation
#### ✅ Code Quality: black, flake8, mypy setup

---

## 🐣 **PHASE 1 — Core Engine & Utilities (2–3 days)**

**Goal:** Create the shared engine for all scrapers.

### Tasks

* Implement utils (fetcher, rate limiter, logger)
* Implement core models and helpers
* Create `configs/sites.yml`

**Output:** Full scraper engine foundation.

---

## 🌐 **PHASE 2 — First Scraper (Wuzzuf) + BaseScraper (3–4 days)**

Build BaseScraper and implement Wuzzuf as the first complete scraper.

**Output:** Working Wuzzuf scraper.

---

## 🧹 **PHASE 3 — Transform Layer (4–5 days)**

Clean, normalize, extract metadata, dedupe.

**Output:** Standardized job objects.

---

## 🛢 **PHASE 4 — Load Layer (2–3 days)**

CSV, SQLite, Parquet, merging, schema.

**Output:** jobs_raw.csv, jobs_clean.csv, jobs.db

---

## 🌍 **PHASE 5 — Additional Scrapers (5–12 days)**

GulfTalent, Tanqeeb, DrJobs, Bayt, NaukriGulf, Laimoon, Akhtaboot.

---

## 🔁 **PHASE 6 — CLI + Pipeline Runner (2–3 days)**

One-command ETL workflow.

---

## 📊 **PHASE 7 — Validation, Logging, Monitoring (1–2 days)**

Add run history, validation, and clear error reporting.

---

## 🚀 **PHASE 8 — Automation & Deployment (1 day)**

Cron job automation + final polish.

---

# ❤️ Contributing

Pull requests are welcome — thank you for contributing! To make contributions easy to review and merge, please follow this short checklist:

- **Fork & Branch:** Fork the repo and create a feature branch named `feat/<short-desc>` or `fix/<short-desc>`.
- **Sync:** Rebase or merge the latest `main` (or `master`) before opening a PR.
- **Tests:** Add or update tests for any new behavior and run `pytest -q` locally.
- **Type & Style:** Ensure code passes linters and type checks (e.g., `black`, `flake8`, `mypy` if configured).
- **Docs:** Update `README.md` or relevant docs when adding features or changing usage.
- **PR Description:** Include a clear description, motivation, and any migration steps; reference any related issues.

If you're adding a scraper for a new job site, follow `extract/example_site.py` as a template and include a small sample output or fixture to help reviewers.

---

# 📜 License

MIT License.

---
