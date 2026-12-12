# Production API image. Build from the repository root:
#   docker build -f deploy/api.Dockerfile -t jobcopilot-api .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FASTEMBED_CACHE_PATH=/opt/fastembed

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY api/pyproject.toml ./
RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir .

# Download the small embedding model at build time so a cold start never waits for it.
RUN python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5')"

COPY api/ ./
COPY data/seed /app/data/seed

RUN useradd --create-home --shell /bin/bash appuser \
    && chown -R appuser:appuser /app /opt/fastembed
USER appuser

EXPOSE 8000
# Migrations run on every start (a no-op when already current), then one worker serves.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*' --workers 1"]
