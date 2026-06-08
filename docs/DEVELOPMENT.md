# Development setup

## Prerequisites

| Tool | Version |
|---|---|
| Docker Desktop / Docker Engine | 24+ |
| Docker Compose | v2 |
| Python | 3.12 (managed by uv) |
| uv | latest — install via `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| make | any |
| git | 2.40+ |

## Initial setup

```bash
git clone https://github.com/your-org/osint-platform.git
cd osint-platform

make bootstrap   # generates .env + installs pre-commit hooks + syncs deps
make up          # boots postgres, redis, mailhog, caddy, observability
```

Visit:
- https://localhost — Caddy root (cert warning is normal, internal CA)
- http://localhost:8025 — MailHog UI
- http://localhost:9090 — Prometheus
- http://localhost:3001 — Grafana (admin / admin)
- http://localhost:16686 — Jaeger

> Phase 2 will add the `api-gateway`, `auth-service`, and `iam-service`
> containers; until then `https://localhost/api/*` responds 503 from Caddy.

## Workspace layout

`uv` runs the monorepo as a workspace. Members:
- `libs/osint-common` — shared library
- `services/api-gateway`, `services/auth-service`, `services/iam-service`
  (created in later phases)

Add a dependency to a specific service:
```bash
uv add fastapi --package osint-common      # to the shared lib
# uv add fastapi --package auth-service    # to a specific service (Phase 2+)
```

## Running tests

```bash
make test            # all tests (uses testcontainers if available)
make test-fast       # unit only (no docker)
make test-security   # security regression tests
make test-compliance # ASVS / NIST / OWASP assertions
```

Tests must NOT mock the database when verifying auth/session/audit code — they
run against a real Postgres + Redis through testcontainers.

## Pre-commit hooks

Installed by `make bootstrap`. Manual run:
```bash
uv run pre-commit run --all-files
```

Hooks: ruff (lint + format), mypy, bandit, gitleaks, conventional-commits,
shellcheck, hadolint, yamllint, sqlfluff.

## Commit conventions

Conventional Commits + DCO sign-off:
```bash
git commit -s -m "feat(auth): add HIBP breach check on register"
```

For security PRs, add `Refs:` lines:
```
Refs: CWE-521, OWASP-API-API2, ASVS-V6.2.5
```

## Adding a new endpoint (Phase 2+)

1. Add Pydantic request/response DTOs (with `extra='forbid'`).
2. Add the route with `summary`, `description`, `responses=`, `tags=`.
3. Add `Depends(require_permission(...))` if authenticated.
4. Update the OpenAPI export (`make export-openapi`).
5. Add a Bruno request in `api-contracts/bruno/...`.
6. Add tests (happy path + BOLA + BOPLA + rate limit + permission denied).
7. Update [docs/COMPLIANCE.md](COMPLIANCE.md) if any control is touched.

## Frequently asked

**Q: How do I see captured emails?**
A: MailHog UI at http://localhost:8025.

**Q: How do I run a one-off Python command inside a service?**
A: `make shell svc=auth-service` then run `uv run python -c '...'`.

**Q: How do I query the DB directly?**
A: `make psql db=auth_db`.

**Q: How do I clear local state?**
A: `make nuke` (destroys volumes — irreversible).
