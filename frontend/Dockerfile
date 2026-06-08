# OSINTIA frontend — multi-stage build, Caddy everywhere.
#
# Stage 1: node, install + Vite build.
# Stage 2: caddy, serves /srv with SPA fallback.
#
# The edge Caddy (deploy/caddy/Caddyfile.dev) proxies "/" here and "/api/*"
# to the api-gateway. This container handles only static serving.

FROM node:20-alpine AS build
WORKDIR /app

COPY package.json package-lock.json* ./
# `npm ci` requires package-lock.json (deterministic prod builds).
# Fall back to `npm install` if missing so a fresh checkout still builds —
# the lock should be committed for reproducible CI / prod builds.
RUN if [ -f package-lock.json ]; then \
        npm ci --no-audit --no-fund; \
    else \
        echo "⚠ no package-lock.json — running npm install (non-deterministic)" && \
        npm install --no-audit --no-fund; \
    fi

COPY tsconfig.json vite.config.ts index.html ./
COPY public ./public
COPY src ./src
RUN npm run build


FROM caddy:2.8-alpine AS runtime
COPY --from=build /app/dist /srv
COPY Caddyfile /etc/caddy/Caddyfile
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=3s CMD wget -qO- http://127.0.0.1/healthz || exit 1
