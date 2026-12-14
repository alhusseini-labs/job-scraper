# Changelog

All notable changes to this project will be documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **Extraction Framework:** Reusable `BaseScraper`, RFC-aligned `RobotsPolicy`, same-site URL guard (`extract/utils/robots.py`), dynamic scraper registry (`extract/registry.py`), and optional Playwright `BrowserFetcher` (`extract/utils/browser.py`).
- **Upgraded Dr.Job Adapter:** Refactored onto `BaseScraper` with `posted_date`, `job_type`, `content_hash`, and HTML fixture contract tests (`tests/fixtures/drjobs/`).
- **Bilingual MENA Transform Layer:** Arabic/English text normalization, Eastern Arabic numeral conversion, PII scrubbing, rule-driven salary/seniority/location/skill extractors (`configs/rules/`), cross-board deduplication, and JSONL quarantine.
- **Load Layer & Migrations:** SQLAlchemy 2.0 ORM (`companies`, `jobs`, `job_skills`, `pipeline_runs`), idempotent upserts with lifecycle tracking (`first_seen_at`, `last_seen_at`, `is_active`), Alembic migrations (`migrations/`), and CSV/date-partitioned Parquet exporters.
- **Orchestration & Production Ops:** `PipelineRunner` with per-site failure isolation, full CLI (`web`, `pipeline`, `transform`, `load`, `status`, `sites`, `scrape`), Prefect flows (`pipeline/flows.py`), webhook drift/failure alerting (`pipeline/alerts.py`), multi-stage `Dockerfile`, and `docker-compose.yml` (PostgreSQL 16 + Prefect + Alembic + scraper + web).
- **Web Dashboard & REST API:** FastAPI backend (`api/`) with Swagger docs (`/docs`) and built-in dark/light SPA dashboard (`api/static/`) featuring Job Explorer, MENA Market Analytics, and Pipeline Control Center.
- **OSS Governance & Docs:** `CODEOWNERS`, `SECURITY.md`, `docs/adr/0001-production-stack.md`, `docs/adding_a_site_adapter.md`, `docs/site_compliance_matrix.md`, and `.pre-commit-config.yaml`.

### Changed
- Replaced unused `selenium` dependency with optional `playwright` extra (`job-scraper[browser]`).
- Standardized `rate_limit` to requests per minute and validated `configs/sites.yml` via Pydantic `SiteConfig`.
- Removed import-time logging side effects in `extract/utils/logger.py`.
