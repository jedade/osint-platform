# Security Policy

## Supported versions

| Version | Supported |
|---------|-----------|
| 1.x     | Yes (current) |
| < 1.0   | No |

## Reporting a vulnerability

**Do not open a public GitHub issue for security vulnerabilities.**

Email: **security@osint-platform.com** (PGP key fingerprint: `TBD`).

Provide:
- Type of issue (e.g., BOLA, SSRF, auth bypass, injection)
- Affected service / endpoint / version
- Step-by-step reproduction
- Proof-of-concept (if available)
- Suggested mitigation (optional)

### Response SLA

| Severity | Acknowledge | Triage | Fix target |
|----------|------------|--------|------------|
| Critical (RCE, auth bypass, data exfiltration) | 24h | 48h | 7 days |
| High (privilege escalation, SSRF, BOLA) | 48h | 5 days | 30 days |
| Medium | 5 days | 14 days | 90 days |
| Low | 14 days | 30 days | Best effort |

We follow [coordinated disclosure](https://www.first.org/cvss/). After fixing, we credit reporters in the [Hall of Fame](docs/SECURITY_HALL_OF_FAME.md) unless anonymity is requested.

## Security commitments

This platform is built against the following references — every change is reviewed for compliance:

- **OWASP ASVS 5.0** — Level 2 minimum
- **NIST SP 800-63B-4** — AAL2 for all users
- **OWASP API Security Top 10 (2023)**
- **OWASP Top 10 (2021)**

The [docs/COMPLIANCE.md](docs/COMPLIANCE.md) matrix tracks each requirement to code + tests.

## Automated security pipeline

Every PR runs:

- **SAST** — `bandit` (Python), `semgrep` (OWASP rulesets)
- **Dependency scan** — `pip-audit`, `safety`, Dependabot
- **Container scan** — `trivy` on every Docker image
- **Secret scan** — `gitleaks` on every commit (pre-commit + CI)
- **License scan** — flag GPL-incompatible deps for the commercial modules

## Cryptographic primitives

| Use case | Primitive |
|----------|-----------|
| Password hash | Argon2id (`m=64MB, t=3, p=4`, salt 16B) |
| JWT signing | RS256 (2048-bit RSA, 90-day rotation) |
| Field encryption at rest | AES-256-GCM with per-field nonce |
| Key derivation | HKDF-SHA-256 |
| Inter-service auth | HMAC-SHA-256 |
| TLS | 1.2 minimum (1.3 preferred), modern cipher suites only |
| CSPRNG | `secrets` module (CPython) |

All primitives come from `cryptography` / `passlib` / `PyJWT` — **no custom crypto**.

## Hardening checklist (production)

See [docs/SECURITY.md](docs/SECURITY.md) for the full operator checklist.
