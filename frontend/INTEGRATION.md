# Wiring the frontend into the platform

The OSINTIA SPA is a Vite app under `osint-platform/frontend/`. It's served by
its own **Caddy** container (Caddy everywhere — no nginx in the stack) and
sits behind the edge Caddy that fronts the api-gateway.

## Dev (single command from repo root)

```bash
make up        # builds + starts EVERYTHING: SPA + api-gateway + auth + iam + DB + observability
make migrate
make seed
```

Open <https://localhost>. The dev Caddy at the edge:

| Path | Routed to |
|---|---|
| `/api/*` | `api-gateway:8000` |
| `/.well-known/jwks.json` | `auth-service:8000` (public, no JWT) |
| `/*` (everything else) | `frontend:80` (this container, Caddy serving the SPA) |

CORS is a non-issue — SPA and API share origin.

## Standalone Vite dev server (optional, for hot-reload)

If you want Vite's HMR instead of rebuilding the Docker image on each change:

```bash
cd frontend
cp .env.example .env       # one-time
npm install
npm run dev                # Vite on http://localhost:5173
```

Vite proxies `/api/*` to `https://localhost` (the edge Caddy) with
`secure: false` so the self-signed cert is accepted. Use `make rebuild-frontend`
to refresh the Dockerized SPA instead of running Vite locally if you prefer
a single-command workflow.

## Production

Production reuses the same compose layout — `docker-compose.prod.yml` (to be
added) swaps Caddy's `local_certs` for Let's Encrypt and points
`CORS_ALLOWED_ORIGINS` at the public domain. No nginx, no Apache, just Caddy
at every layer.

## CSP

The edge Caddy already injects a strict CSP via `osint_common.security_headers`.
If you self-host the Google Fonts the SPA depends on, drop the WOFF2s into
`frontend/public/fonts/` and tighten `style-src` to drop `'unsafe-inline'`.

## Cookie & token handling

The auth-service is expected to set the refresh token as an `HttpOnly Secure
SameSite=Lax` cookie scoped to the API origin. The SPA never touches it; the
fetch wrapper just rides along with `credentials: "include"`. The short-lived
access token lives in memory only (Zustand store) so an XSS payload can't
read it from `localStorage`/`sessionStorage`.

If the auth-service still returns the refresh token in the JSON body, the SPA
falls back to keeping it in the Zustand store. Switch to cookie-only once the
backend stops emitting it in the body — the SPA already sends
`credentials: "include"`, so no client change is needed.
