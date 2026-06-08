# Multi-stage Dockerfile for auth-service.
# - builder: uses uv to resolve + install deps into a venv
# - runtime: minimal slim image, non-root user, read-only-friendly layout
#
# Build from repo root:
#   docker build -f deploy/docker/auth-service.Dockerfile -t auth-service:dev .

# ============================================================================
# Stage 1: builder
# ============================================================================
FROM python:3.14-slim-bookworm AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

# uv binary (lightweight, no Rust toolchain needed)
COPY --from=ghcr.io/astral-sh/uv:0.4.20 /uv /uvx /bin/

WORKDIR /app

# Copy workspace manifests first for max layer caching
COPY pyproject.toml uv.lock* ./
COPY libs/osint-common/pyproject.toml libs/osint-common/
COPY services/auth-service/pyproject.toml services/auth-service/

# Resolve + install dependencies into a project venv
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project --package auth-service || \
    uv sync --no-install-project --package auth-service

# Now copy source code (changes here invalidate fewer layers)
COPY libs/osint-common libs/osint-common
COPY services/auth-service services/auth-service

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --package auth-service || \
    uv sync --package auth-service

# ============================================================================
# Stage 2: runtime
# ============================================================================
FROM python:3.14-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

# Minimal runtime deps + tini (PID 1 + signal forwarding)
RUN apt-get update \
    && apt-get install -y --no-install-recommends tini curl \
    && rm -rf /var/lib/apt/lists/* /var/cache/apt/*

# Non-root user
RUN groupadd --gid 10001 app \
    && useradd  --uid 10001 --gid app --home /app --shell /usr/sbin/nologin app

WORKDIR /app

# Copy venv + source from builder
COPY --from=builder --chown=app:app /app/.venv /app/.venv
COPY --from=builder --chown=app:app /app/libs /app/libs
COPY --from=builder --chown=app:app /app/services/auth-service /app/services/auth-service

# Workdir for the actual service
WORKDIR /app/services/auth-service

USER app

EXPOSE 8000
EXPOSE 9100

HEALTHCHECK --interval=10s --timeout=3s --start-period=15s --retries=5 \
    CMD curl --fail --silent http://localhost:8000/health || exit 1

ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["uvicorn", "auth_service.main:app", \
     "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips=*", \
     "--no-server-header"]

# ============================================================================
# Dev target — hot reload, mounted source
# ============================================================================
FROM runtime AS dev
USER root
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
USER app
CMD ["uvicorn", "auth_service.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
