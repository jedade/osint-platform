# Playwright UI smoke tests

End-to-end tests that drive a real browser through the full stack
(SPA → Caddy → api-gateway → auth-service / iam-service → Postgres / Redis →
MailHog) booted by `make up`.

## Run locally

```bash
# 1. Boot the dev stack (from the repo root)
make up
make migrate
make seed

# 2. Install Playwright + Chromium (one-time)
cd tests/e2e-playwright
npm ci
npm run install-browsers

# 3. Run the tests
npm test                 # headless
npm run test:headed      # with a real browser window
npm run test:ui          # Playwright UI explorer
```

The dev Caddy uses a self-signed cert; the Playwright config sets
`ignoreHTTPSErrors: true` so the browser accepts it without intervention.

## What's covered

| File | Coverage |
|------|----------|
| `01-onboarding.spec.ts` | Golden path: register → email-verify → login → MFA (if enabled) → policy signing → land on dashboard |
| `02-security.spec.ts` | API3 mass-assignment, gateway header stripping, anti-enumeration, JWKS reachable, SPA security headers |

Each test pulls verification tokens / MFA / policy OTP codes directly from
MailHog's REST API (`http://localhost:8025`), so the browser → email → browser
round trip stays fully automated.

## CI

`.github/workflows/ci.yml` will run these on PR once we wire it up — for now
they're meant for the developer-loop smoke before merging UI changes.

To run against staging instead of the local dev stack:

```bash
BASE_URL=https://api.staging.example.com MAILHOG_URL=... npm test
```
