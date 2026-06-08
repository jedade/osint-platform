# Security (engineering details)

This file is the engineering-facing security doc. For the public disclosure
policy, see [/SECURITY.md](../SECURITY.md) at the repo root.

## Security principles (10)

1. **Defense in depth** — multiple independent layers per control.
2. **Least privilege** — services, DB users, containers, network paths.
3. **Fail secure** — on error, refuse; never default-allow.
4. **Zero trust between services** — every inter-service hop is HMAC-signed
   and audited.
5. **No secrets in code/logs** — Vault/Infisical in prod, env in dev, structlog
   scrubber as a safety net.
6. **Untrusted input by default** — Pydantic v2 strict + JSON Schema validation
   for every boundary.
7. **Auditable by design** — every sensitive action writes an immutable audit
   log with a hash chain.
8. **Crypto from libraries** — `cryptography`, `passlib`, `PyJWT`. Never roll
   our own.
9. **Rate limiting everywhere** — per IP, per email, per user, per endpoint.
10. **Server-side validation only** — frontend validation is UX, never security.

## Cryptographic primitives

| Purpose | Primitive | Library |
|---|---|---|
| Password hash | Argon2id (`m=64MB, t=3, p=4`) | `passlib[argon2]` |
| JWT signing | RS256 (RSA-2048, rotated every 90 days) | `PyJWT` (uses `cryptography`) |
| Field encryption (at rest) | AES-256-GCM, per-field nonce | `cryptography` |
| Key derivation | HKDF-SHA-256 | `cryptography` |
| Inter-service auth | HMAC-SHA-256 | stdlib `hmac` |
| MFA email code hash | bcrypt | `passlib[bcrypt]` |
| CSPRNG | `secrets.token_bytes / token_urlsafe / randbelow` | stdlib |
| TLS | 1.2 minimum, 1.3 preferred, modern cipher suites | Caddy |

## Threat-model anchors (STRIDE)

| Threat | Primary mitigation |
|---|---|
| **S**poofing | RS256 JWT + JWKS, HMAC inter-service, OAuth PKCE+nonce |
| **T**ampering | AES-GCM AEAD, JWT signature, audit-log hash chain |
| **R**epudiation | Immutable audit_logs + login_attempts with IP/UA |
| **I**nformation disclosure | Field encryption, PII scrubber, 404-not-403 on BOLA |
| **D**enial of service | Rate limits, body size cap, query timeouts, pool sizes |
| **E**levation of privilege | RBAC + ABAC, re-auth (NIST §7.2), mass-assignment guard |

See [THREAT_MODEL.md](THREAT_MODEL.md) for per-service detail.

## Production hardening checklist

Before promoting an image to production, all of the following must be **YES**:

### Runtime
- [ ] `ENV=production` (Pydantic Settings refuses `DEBUG=true` if so)
- [ ] `ENABLE_DOCS=false`
- [ ] Containers run as non-root (UID/GID ≥ 10000)
- [ ] Read-only root filesystem
- [ ] No capabilities granted beyond `NET_BIND_SERVICE` (and only if needed)
- [ ] seccomp profile = default; AppArmor enabled where available
- [ ] Resource limits set (CPU + memory)
- [ ] Health probes configured

### Network
- [ ] Postgres + Redis ONLY on the `data` network (no public ports)
- [ ] Caddy is the SOLE public ingress
- [ ] CORS allowlist configured (no `*`)
- [ ] TLS 1.2 minimum, 1.3 preferred (Caddy default ✓)
- [ ] HSTS preload-eligible

### Secrets
- [ ] All secrets come from Vault / Infisical, never env vars
- [ ] JWT signing keys not on disk in plaintext (encrypted with master key)
- [ ] Field encryption master key sourced from secrets manager
- [ ] HMAC inter-service secret rotated ≤ 30 days ago

### Logging & audit
- [ ] structlog JSON output to stdout (collected centrally)
- [ ] PII scrubber processor enabled
- [ ] `audit_logs` integrity check job scheduled (daily)
- [ ] Security event metrics exported to Prometheus

### Backups
- [ ] Postgres logical + physical backups scheduled (daily + WAL)
- [ ] Backups stored off-host AND encrypted at rest
- [ ] Restore drill ran ≤ 30 days ago

### Monitoring & alerts
- [ ] Alerts on: `5xx > 1%`, login failure spike, BOLA event, audit-chain break,
  HMAC-replay attempt, JWT-validation failure spike
- [ ] On-call rotation defined; runbook linked in alerts

### Supply chain
- [ ] Images signed (cosign) and SBOM published
- [ ] All dependencies pinned (uv.lock committed)
- [ ] Trivy + pip-audit zero CRITICAL / HIGH in latest build

## See also
- [/SECURITY.md](../SECURITY.md) — disclosure policy
- [COMPLIANCE.md](COMPLIANCE.md) — ASVS / NIST / OWASP traceability matrix
- [INCIDENT_RESPONSE.md](INCIDENT_RESPONSE.md) — runbook
