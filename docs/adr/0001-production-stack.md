# ADR 0001 — Production Service Stack (PostgreSQL 16, Prefect, Playwright, Parquet)

- **Status:** Accepted
- **Date:** 2026-12-15

## Context

`job-scraper` is built as an open-source portfolio project demonstrating production-grade Data Engineering architecture for MENA job boards. We need a stack that:
1. Runs cleanly locally for contributors (`pytest`, SQLite) and identically in production containers.
2. Supports relational queries & lifecycle upserts alongside columnar analytics exports.
3. Handles modern JavaScript-rendered job boards optionally without bloating the base HTTP image.

## Decisions

1. **Database: PostgreSQL 16 + SQLAlchemy 2.0 + Alembic (SQLite for unit tests)**
   - PostgreSQL provides reliable transactional upserts, JSON support, and indexing for job lifecycle tracking (`first_seen_at`, `last_seen_at`, `is_active`).
   - SQLAlchemy 2.0 + Alembic keep schema migrations versioned and portable.
2. **Analytical Export: Date-partitioned Parquet (`pyarrow`) + CSV**
   - Partitioning by `dt=YYYY-MM-DD` enables downstream DuckDB/dbt/BI analysis without re-scanning full history.
3. **Orchestration: Prefect 3 (over Apache Airflow)**
   - Prefect is lightweight, Python-native, easy to spin up in `docker-compose.yml`, and avoids Airflow's heavy multi-container footprint for a portfolio/open-source repo.
4. **Browser Automation: Optional Playwright extra (`job-scraper[browser]`) over Selenium**
   - Playwright is faster, more deterministic in CI/Docker, and ships cleanly as a separate Docker stage (`target: browser`) so HTTP-only deployments stay slim.
5. **Observability: Structured `PipelineRun` audit table + Webhook Drift Alerts**
   - Zero-yield and partial/failed runs trigger webhook alerts (`pipeline/alerts.py`) to catch site markup drift early.
