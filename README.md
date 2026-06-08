<<<<<<< HEAD
# osint-platform
Nouvelle version de RECONIA 
=======
# OSINT Platform

Security-first OSINT platform — SaaS and self-hosted (open source).

[![CI](https://github.com/your-org/osint-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/your-org/osint-platform/actions/workflows/ci.yml)
[![Security Scan](https://github.com/your-org/osint-platform/actions/workflows/security-scan.yml/badge.svg)](https://github.com/your-org/osint-platform/actions/workflows/security-scan.yml)
[![License: AGPL v3](https://img.shields.io/badge/License-AGPL_v3-blue.svg)](https://www.gnu.org/licenses/agpl-3.0)

> Phase 1 (current): API Gateway + Auth Service + IAM Service.

## Compliance targets

- **OWASP ASVS 5.0** — Level 2 (all 16 applicable categories)
- **NIST SP 800-63B-4** — AAL2 for all users
- **OWASP API Security Top 10 (2023)** — full coverage
- **OWASP Top 10 (2021)** — full coverage
- **CWE/SANS Top 25** — referenced in commits/PRs
- **GDPR/RGPD** — data minimization, right to erasure, audit trail
- **PCI DSS v4.0** — preparation (no card processing yet)

See [docs/COMPLIANCE.md](docs/COMPLIANCE.md) for the full traceability matrix.

## Quickstart

Requirements: Docker 24+, Docker Compose v2, `make`, `uv` (Python package manager).

```bash
# 1. Clone
git clone https://github.com/your-org/osint-platform.git
cd osint-platform

# 2. Bootstrap local secrets (non-committed)
./scripts/generate_secrets.sh

# 3. Boot the stack (postgres, redis, mailhog, caddy, services)
make up

# 4. Run migrations + seed permissions/roles/admin
make migrate
make seed

# 5. Smoke test
make test-e2e

# 6. Open the API
open https://localhost/api/scalar      # modern UI (recommended)
open https://localhost/api/docs        # Swagger UI (interactive)
open https://localhost/api/redoc       # ReDoc (read-only)
open http://localhost:8025             # MailHog (captured emails)
open http://localhost:3001             # Grafana (admin / admin)
open http://localhost:16686            # Jaeger (traces)
```

The dev Caddy uses a self-signed cert — accept the browser warning on first visit.

## Architecture (Phase 1)

```
            ┌──────────────┐
            │     Caddy    │  TLS, HSTS, security headers
            │ :443 (HTTP/3)│
            └──────┬───────┘
                   │
            ┌──────▼───────┐
            │ api-gateway  │  JWT validation, rate limit, routing
            └──┬───────┬───┘
               │       │
        ┌──────▼─┐  ┌──▼──────────┐
        │ auth-  │  │ iam-service │
        │service │  │             │
        └───┬────┘  └──┬──────────┘
            │          │
       ┌────▼──┐   ┌───▼───┐
       │auth_db│   │iam_db │
       └───────┘   └───────┘
                   │
            ┌──────▼───────┐
            │    Redis     │  cache, rate-limit, queue
            └──────────────┘
```

Three isolated Docker networks (`public`, `app`, `data`) enforce least-privilege networking.

## Documentation

| Doc | Purpose |
|---|---|
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | System architecture, service contracts |
| [SECURITY.md](docs/SECURITY.md) | Security policy + disclosure process |
| [COMPLIANCE.md](docs/COMPLIANCE.md) | ASVS / NIST / OWASP traceability matrix |
| [THREAT_MODEL.md](docs/THREAT_MODEL.md) | STRIDE threat model per service |
| [AUTH_FLOWS.md](docs/AUTH_FLOWS.md) | Authentication sequence diagrams |
| [API.md](docs/API.md) | API usage guide (pagination, errors, versioning) |
| [DEPLOYMENT.md](docs/DEPLOYMENT.md) | Dev / staging / production deployment |
| [DEVELOPMENT.md](docs/DEVELOPMENT.md) | Local dev setup |
| [TESTING.md](docs/TESTING.md) | Test pyramid + security tests |
| [INCIDENT_RESPONSE.md](docs/INCIDENT_RESPONSE.md) | Security incident runbook |

## License

This project is licensed under the **GNU AGPL v3.0** for the core platform. See [LICENSE](LICENSE).

Some optional commercial-only modules will be licensed separately under a dedicated commercial license.

## Security

- See [SECURITY.md](SECURITY.md) for the responsible-disclosure process.
- Do **not** report security issues via public GitHub issues.
>>>>>>> 2365cee (initialisation du projet)
