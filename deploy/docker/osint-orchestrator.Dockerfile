# osint-orchestrator Dockerfile (same pattern as auth/iam).

FROM python:3.12-slim-bookworm AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

COPY --from=ghcr.io/astral-sh/uv:0.4.20 /uv /uvx /bin/

WORKDIR /app

COPY pyproject.toml uv.lock* ./
COPY libs/osint-common/pyproject.toml libs/osint-common/
COPY services/osint-orchestrator/pyproject.toml services/osint-orchestrator/

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project --package osint-orchestrator || \
    uv sync --no-install-project --package osint-orchestrator

COPY libs/osint-common libs/osint-common
COPY services/osint-orchestrator services/osint-orchestrator

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --package osint-orchestrator || uv sync --package osint-orchestrator


FROM python:3.12-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

RUN apt-get update \
    && apt-get install -y --no-install-recommends tini curl \
    && rm -rf /var/lib/apt/lists/* /var/cache/apt/*

RUN groupadd --gid 10003 app \
    && useradd  --uid 10003 --gid app --home /app --shell /usr/sbin/nologin app

WORKDIR /app

COPY --from=builder --chown=app:app /app/.venv /app/.venv
COPY --from=builder --chown=app:app /app/libs /app/libs
COPY --from=builder --chown=app:app /app/services/osint-orchestrator /app/services/osint-orchestrator

WORKDIR /app/services/osint-orchestrator

USER app

EXPOSE 8000
EXPOSE 9100

HEALTHCHECK --interval=10s --timeout=3s --start-period=15s --retries=5 \
    CMD curl --fail --silent http://localhost:8000/health || exit 1

ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["uvicorn", "osint_orchestrator.main:app", \
     "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips=*", \
     "--no-server-header"]


FROM runtime AS dev
USER root
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
USER app
CMD ["uvicorn", "osint_orchestrator.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
