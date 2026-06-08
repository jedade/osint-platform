# iam-service Dockerfile (same pattern as auth-service.Dockerfile).

FROM python:3.12-slim-bookworm AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

COPY --from=ghcr.io/astral-sh/uv:0.4.20 /uv /uvx /bin/

WORKDIR /app

COPY pyproject.toml uv.lock* ./
COPY libs/osint-common/pyproject.toml libs/osint-common/
COPY services/iam-service/pyproject.toml services/iam-service/

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project --package iam-service || \
    uv sync --no-install-project --package iam-service

COPY libs/osint-common libs/osint-common
COPY services/iam-service services/iam-service

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --package iam-service || uv sync --package iam-service


FROM python:3.12-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

RUN apt-get update \
    && apt-get install -y --no-install-recommends tini curl \
    && rm -rf /var/lib/apt/lists/* /var/cache/apt/*

RUN groupadd --gid 10002 app \
    && useradd  --uid 10002 --gid app --home /app --shell /usr/sbin/nologin app

WORKDIR /app

COPY --from=builder --chown=app:app /app/.venv /app/.venv
COPY --from=builder --chown=app:app /app/libs /app/libs
COPY --from=builder --chown=app:app /app/services/iam-service /app/services/iam-service

WORKDIR /app/services/iam-service

USER app

EXPOSE 8000
EXPOSE 9100

HEALTHCHECK --interval=10s --timeout=3s --start-period=15s --retries=5 \
    CMD curl --fail --silent http://localhost:8000/health || exit 1

ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["uvicorn", "iam_service.main:app", \
     "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips=*", \
     "--no-server-header"]


FROM runtime AS dev
USER root
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
USER app
CMD ["uvicorn", "iam_service.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
