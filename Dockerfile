# syntax=docker/dockerfile:1

FROM python:3.11-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN groupadd --system appuser && useradd --system --gid appuser appuser

COPY pyproject.toml README.md LICENSE alembic.ini ./
COPY api/ ./api/
COPY core/ ./core/
COPY extract/ ./extract/
COPY transform/ ./transform/
COPY load/ ./load/
COPY pipeline/ ./pipeline/
COPY job_scraper/ ./job_scraper/
COPY configs/ ./configs/
COPY migrations/ ./migrations/
COPY cli.py ./

RUN pip install --upgrade pip && pip install ".[orchestration]"

RUN mkdir -p /app/data/raw /app/data/intermediate /app/data/processed /app/data/quarantine /app/data/logs \
    && chown -R appuser:appuser /app

USER appuser

ENTRYPOINT ["job-scraper"]
CMD ["status"]


# Optional stage with Playwright Chromium for JS-rendered boards (fetch_mode: browser)
FROM base AS browser

USER root
RUN pip install ".[browser]" && playwright install --with-deps chromium
USER appuser
