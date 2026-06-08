# Threat model

STRIDE per service. Updated whenever a service's surface changes.

## api-gateway

| Threat | Vector | Mitigation |
|---|---|---|
| Spoofing | Forged JWT (`alg=none`, HS256 with public key, kid forgery) | Strict RS256 allowlist; JWKS lookup with cache; `jti` blacklist |
| Tampering | Header injection / smuggling | Caddy strips hop-by-hop; api-gateway only forwards a curated allowlist of headers |
| Repudiation | User denies an action | Request-ID propagation; access logs + audit logs |
| Info disclosure | Stack traces in error responses | `errors/base.py` returns generic envelope; never `traceback` in response |
| DoS | Slowloris, big-bodies, query flooding | Caddy timeouts; 1 MB body cap; per-route rate limits; pagination caps |
| Elevation of privilege | Path traversal in route matching, mass assignment | FastAPI strict routing; DTOs `extra='forbid'`; per-route `require_permission` |

## auth-service

| Threat | Vector | Mitigation |
|---|---|---|
| Spoofing | Account takeover via brute force / cred stuffing | NIST §5.2.2 lockout; HIBP breach check; MFA |
| Spoofing | OAuth provider spoofing | Validate iss + aud + signature of ID token; verify provider's `email_verified` |
| Tampering | Manipulating refresh-token rotation | Refresh token family — reuse triggers full family revocation |
| Tampering | JWT private key compromise | Encrypted-at-rest with HKDF-derived key; rotation every 90 days |
| Repudiation | Disputed login | `login_attempts` + `active_sessions` with IP/UA/timestamps |
| Info disclosure | Email enumeration on register/login/reset | SAME response message + timing for "user not found" and "wrong password" |
| Info disclosure | MFA code leakage in logs | structlog PII scrubber masks codes/tokens |
| DoS | Login flood | Per-IP + per-email rate limits |
| Elevation | Forged JWT claims | Server-side claim derivation; no client-supplied permissions accepted |

## iam-service

| Threat | Vector | Mitigation |
|---|---|---|
| Spoofing | Cross-tenant access via guessed IDs | API1 BOLA: `assert_org_member` returns 404 (not 403) |
| Tampering | Mass-assignment on PUT /users/{id} | UserUpdateDTO whitelists fields; `extra='forbid'` |
| Tampering | Audit log alteration | `audit_logs` is append-only via Postgres RULE; hash-chained `previous_hash`/`current_hash`; integrity job daily |
| Repudiation | "I didn't grant that role" | `audit_logs` records actor/target/action with IP/UA |
| Info disclosure | Returning admin-only fields in self view | DTO split: UserPublic / UserSelf / UserAdmin |
| DoS | Pathological filter queries | Bounded `limit`; DB-side query timeout 5s |
| Elevation | User self-promoting to admin | `is_platform_admin` flag never settable via API — only via seed script with full audit |

## Outbound OSINT requests (Phase 2+)

The OSINT scanner makes a LOT of outbound HTTP calls on user-supplied targets.
This is by far our most dangerous surface.

| Threat | Mitigation |
|---|---|
| **SSRF to private network** | [`SafeHTTPClient`](../libs/osint-common/osint_common/ssrf/client.py) validates URL + resolves DNS + blocks private/reserved ranges + blocks 169.254.169.254 metadata + blocks bad schemes (file://, gopher://, etc.) + re-validates on each redirect |
| **DNS rebind** | Pin connection to resolved IP (Phase 2 enhancement) |
| **Slow-loris / large-body** | Strict timeouts + max response bytes |
| **TLS bypass** | Verify TLS certs (httpx default); no `verify=False` |
| **Provider-side prompt-injection** | Parse responses via Pydantic schemas; never `eval`/`exec` on response content |

## Outbox / event consumers

| Threat | Mitigation |
|---|---|
| Event tampering in Redis | Redis on `data` network only; AUTH required; future: TLS in prod |
| Replay of consumed events | Consumers idempotent by `event_id` (UUID) |
| Poison message | Failed-publish counter; after N failures, move to DLQ table for manual review |
