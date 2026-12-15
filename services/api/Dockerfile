FROM python:3.12-slim AS builder

WORKDIR /build
COPY services/api/requirements.txt ./requirements.txt
COPY services/api/requirements-ai.txt ./requirements-ai.txt
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip wheel --no-cache-dir --wheel-dir /wheels -r requirements.txt -r requirements-ai.txt

FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_REPO_ROOT=/app \
    API_HOST=0.0.0.0 \
    API_PORT=8000

RUN groupadd --system appgrp && useradd --system --gid appgrp --create-home appusr
WORKDIR /app

COPY --from=builder /wheels /wheels
RUN python -m pip install --no-cache-dir --no-index --find-links=/wheels /wheels/* \
    && rm -rf /wheels

COPY services/api/alembic.ini ./alembic.ini
COPY services/api/requirements.txt ./services/api/requirements.txt
COPY services/api/requirements-ai.txt ./services/api/requirements-ai.txt
COPY services/api/migrations ./migrations
COPY services/api/app ./app
COPY data/demo_sales.csv /app/data/demo_sales.csv

RUN mkdir -p /app/data/lake /app/data/metadata /app/data/quality /app/data/models /app/data/backups /app/data/sources /app/data/messaging /app/data/avatars /app/data/commerce /app/data/cskh \
    && chown -R appusr:appgrp /app/data \
    && chmod -R a+rX,go-w /app/app /app/migrations

USER appusr
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=25s --retries=4 \
  CMD python -c "import urllib.request; r = urllib.request.urlopen('http://127.0.0.1:8000/health/ready', timeout=4); raise SystemExit(0 if r.status == 200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
