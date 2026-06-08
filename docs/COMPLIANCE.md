# Compliance traceability matrix

For each requirement in **OWASP ASVS 5.0 Level 2**, **NIST SP 800-63B-4 (AAL2)**,
and **OWASP API Security Top 10 (2023)**, this matrix points to the
implementing code/test and shows the current status.

Status legend:
- ✅ Implemented and tested
- 🟡 Partially implemented (Phase 1 scope)
- ⬜ Planned for later phase
- ➖ Not applicable

> Phase 1 is **foundation + auth + IAM**. Some controls (e.g. WebAuthn, full
> file-upload pipeline) are deferred to later phases and explicitly marked ⬜.

---

## OWASP ASVS 5.0 Level 2

### V1 — Encoding & Sanitization
| Req | Description | Status | Where |
|---|---|---|---|
| V1.1.x | Output encoding per context | ⬜ Phase 2 | rendered server-side templates avoided; JSON only |
| V1.2.x | SQL parameterization (no string concat) | ✅ | SQLAlchemy 2.0 + bound params throughout |
| V1.3.x | OS command injection prevention | ✅ | no shell invocation in app code; bandit B602/B603 enforced |
| V1.4.x | LDAP / XPath / template injection | ➖ | no LDAP, no template engine in API responses |

### V2 — Validation & Business Logic
| Req | Status | Where |
|---|---|---|
| V2.x — server-side validation of all inputs | ✅ | Pydantic v2 with `extra='forbid'` on every DTO |
| V2.x — business-logic limits enforced server-side | 🟡 | per-endpoint rate limits + pagination caps |

### V3 — Web Frontend Security
| Req | Status | Where |
|---|---|---|
| V3.1 — secure cookies (Secure, HttpOnly, SameSite) | ✅ | api-gateway middleware (Phase 2) |
| V3.4 — Content Security Policy | ✅ | [`security_headers.py`](../libs/osint-common/osint_common/security_headers.py) + Caddyfile |
| V3.5 — Referrer-Policy | ✅ | same |

### V4 — API & Web Service
| Req | Status | Where |
|---|---|---|
| V4.1 — input from trusted source only after authn/authz | ✅ | api-gateway validates JWT before forwarding |
| V4.2 — HTTPS enforced | ✅ | Caddy auto-redirects http → https |
| V4.3 — versioning + deprecation | ✅ | `/api/v1/...` + `Sunset` header policy |

### V5 — File Handling
| Req | Status | Notes |
|---|---|---|
| V5.x | ⬜ Phase 2 | avatar uploads, content-type sniffing, AV scan |

### V6 — Authentication
| Req | Description | Status | Where |
|---|---|---|---|
| V6.1 — generic error messages | ✅ Phase 2 | [`errors/base.py`](../libs/osint-common/osint_common/errors/base.py) `AuthenticationError` |
| V6.2.1 — Argon2id for passwords | ✅ Phase 2 | passlib config in auth-service |
| V6.2.4 — password policy ≥12 chars, no composition rules | ✅ | [`validators/password.py`](../libs/osint-common/osint_common/validators/password.py) |
| V6.2.5 — check breach corpora | ✅ | HIBP k-anonymity in [`validators/password.py`](../libs/osint-common/osint_common/validators/password.py) |
| V6.3 — account lockout | ✅ Phase 2 | `credentials.failed_attempts` + `locked_until` (NIST §5.2.2) |
| V6.4 — MFA available | ✅ Phase 2 | email OOB (NIST §5.1.3); TOTP/WebAuthn Phase 2 |
| V6.5 — credential storage (no plaintext) | ✅ | only Argon2id hashes stored |

### V7 — Session Management
| Req | Description | Status | Where |
|---|---|---|---|
| V7.1 — session binding to device fingerprint | ✅ Phase 2 | `refresh_tokens.device_fingerprint` |
| V7.2 — idle + absolute timeout | ✅ Phase 2 | `active_sessions.idle_timeout_minutes` / `absolute_timeout_at` |
| V7.3 — server-side termination | ✅ Phase 2 | revoke refresh family on logout |
| V7.4 — re-auth for sensitive actions | ✅ | [`authz/checks.py`](../libs/osint-common/osint_common/authz/checks.py) `assert_recent_full_auth` |

### V8 — Authorization
| Req | Description | Status | Where |
|---|---|---|---|
| V8.1 — deny by default | ✅ | every route requires explicit `require_permission` |
| V8.2 — BOLA prevention | ✅ | [`authz/checks.py`](../libs/osint-common/osint_common/authz/checks.py) `assert_org_member` returns 404 |
| V8.3 — BFLA prevention | ✅ | RBAC `require_permission` + tests per endpoint |
| V8.4 — BOPLA / mass-assignment prevention | ✅ | DTOs `extra='forbid'`; UserUpdateDTO whitelist |

### V9 — Self-contained Tokens
| Req | Description | Status | Where |
|---|---|---|---|
| V9.1 — RS256, refuse `alg=none` / HS256 | ✅ | strict allowlist in JWT validator (Phase 2) |
| V9.2 — validate iss/aud/exp/nbf/iat/jti | ✅ | [`auth/context.py`](../libs/osint-common/osint_common/auth/context.py) `JWTClaims` |
| V9.3 — revocation list (jti) | ✅ Phase 2 | Redis-backed JTI blacklist |

### V10 — OAuth & OIDC
| Req | Status | Notes |
|---|---|---|
| V10.x | ⬜ Phase 2 | PKCE+state+nonce; provider email_verified enforcement |

### V11 — Cryptography
| Req | Status | Where |
|---|---|---|
| V11.1 — approved algos, key rotation | ✅ | RS256/AES-GCM/HKDF; 90-day RSA rotation |
| V11.2 — CSPRNG | ✅ | `secrets` module everywhere |
| V11.3 — secrets management | 🟡 Phase 1 dev | Vault/Infisical in prod; env in dev |

### V12 — Secure Communication
| Req | Status | Notes |
|---|---|---|
| V12.1 — TLS 1.2+ | ✅ | Caddy defaults |
| V12.2 — cert validation on outbound | ✅ | httpx default; SSRF client pins resolved IP |

### V13 — Configuration
| Req | Status | Where |
|---|---|---|
| V13.1 — secrets not in source | ✅ | gitleaks in pre-commit + CI |
| V13.2 — secure defaults in prod | ✅ | Pydantic Settings refuses `DEBUG=true` in prod |
| V13.3 — minimal images, non-root | ✅ Phase 2 | multi-stage Dockerfiles + non-root user |

### V14 — Data Protection
| Req | Status | Where |
|---|---|---|
| V14.1 — classification & retention | 🟡 | per-table comments document classification |
| V14.2 — at-rest encryption | ✅ | AES-GCM field encryption for tokens/keys; pg-level encryption volume in prod |
| V14.3 — PII minimisation | ✅ | DTOs separate public/self/admin views |
| V14.4 — security headers | ✅ | [`security_headers.py`](../libs/osint-common/osint_common/security_headers.py) |

### V15 — Secure Coding & Architecture
| Req | Status | Notes |
|---|---|---|
| V15.x | ✅ | code review on every change; static analysis (ruff S-rules + bandit + semgrep) |

### V16 — Security Logging, Errors, Auditing
| Req | Status | Where |
|---|---|---|
| V16.1 — log security events | ✅ | structlog + SECURITY_EVENTS_TOTAL Prometheus counter |
| V16.2 — no PII / secrets in logs | ✅ | [`logging/scrubber.py`](../libs/osint-common/osint_common/logging/scrubber.py) |
| V16.3 — audit immutability | ✅ Phase 2 | `audit_logs` append-only via Postgres rules + hash chain |
| V16.4 — generic external error messages | ✅ | [`errors/base.py`](../libs/osint-common/osint_common/errors/base.py) |

### V17 — WebRTC
➖ Not applicable.

---

## NIST SP 800-63B-4 (AAL2)

| Section | Requirement | Status | Where |
|---|---|---|---|
| §5.1.1.2 | Memorized secrets — min length, max ≥64, no composition rules, breach check | ✅ | [`validators/password.py`](../libs/osint-common/osint_common/validators/password.py) |
| §5.1.1.3 | No periodic expiration without evidence of compromise | ✅ | no expiration job; only force-change on compromise event |
| §5.1.3 | Out-of-band authenticator (email code) acceptable for AAL2 | ✅ Phase 2 | `mfa_challenges` table |
| §5.1.3.3 | OOB secret valid ≤10 min | ✅ Phase 2 | `mfa_challenges.expires_at` |
| §5.2.2 | Rate limiting on consecutive failed attempts | ✅ Phase 2 | `credentials.failed_attempts` + lockout schedule |
| §5.2.8 | Verifier compromise resistance — slow hash | ✅ Phase 2 | Argon2id |
| §7.1 | Session bindings | ✅ Phase 2 | device_fingerprint on refresh_tokens & active_sessions |
| §7.2 | Reauthentication — 12h max for AAL2 sensitive ops | ✅ | [`authz/checks.py`](../libs/osint-common/osint_common/authz/checks.py) `assert_recent_full_auth` |

---

## OWASP API Security Top 10 (2023)

| ID | Risk | Status | Where |
|---|---|---|---|
| API1 | BOLA | ✅ | [`authz/checks.py`](../libs/osint-common/osint_common/authz/checks.py) `assert_org_member` (returns 404, not 403); test in tests/security |
| API2 | Broken Authentication | ✅ Phase 2 | auth-service entire surface |
| API3 | BOPLA | ✅ | DTOs `extra='forbid'`, per-view DTOs (UserPublic/Self/Admin) |
| API4 | Unrestricted Resource Consumption | ✅ | pagination caps (`pagination/page.py`), 1MB body cap (Phase 2 middleware), rate limits |
| API5 | BFLA | ✅ | `require_permission` decorator + RBAC seed |
| API6 | Unrestricted access to sensitive flows | ✅ Phase 2 | MFA + per-flow rate limits |
| API7 | SSRF | ✅ | [`ssrf/validator.py`](../libs/osint-common/osint_common/ssrf/validator.py) + [`ssrf/client.py`](../libs/osint-common/osint_common/ssrf/client.py); test suite |
| API8 | Security misconfiguration | ✅ | Pydantic Settings refuses `DEBUG=true` in prod; CSP; CORS allowlist |
| API9 | Improper inventory management | ✅ | versioned `/api/v1/`, OpenAPI exported per build, `Sunset` header policy |
| API10 | Unsafe consumption of APIs | 🟡 Phase 2 | provider response Pydantic schemas + timeouts (when scanners ship) |

---

## How to update this matrix

Whenever you add a new control or test, update the row(s) above. The
`docs/COMPLIANCE.md updated` checkbox on the PR template enforces this.
