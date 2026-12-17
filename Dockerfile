# Development-only Linux container for the AEGIS backend.
# The Windows desktop release remains the supported production deployment.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/backend

WORKDIR /app

COPY pyproject.toml README.md ./
COPY backend ./backend
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir . \
    && groupadd --system aegis \
    && useradd --system --gid aegis --home-dir /data aegis \
    && mkdir -p /data \
    && chown aegis:aegis /data

COPY alembic.ini ./alembic.ini

USER aegis
EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/api/v1/health', timeout=3)"

CMD ["python", "-m", "app"]
