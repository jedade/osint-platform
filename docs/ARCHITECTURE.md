# Architecture

## Topology (Phase 1)

```mermaid
flowchart LR
  client[Browser / CLI / Mobile] -->|HTTPS| caddy[Caddy<br/>TLS · HSTS · h3]
  caddy --> gw[api-gateway<br/>JWT validation · rate limit · routing]
  gw -->|HMAC + JWT| auth[auth-service<br/>register · login · MFA · OAuth · JWKS]
  gw -->|HMAC + JWT| iam[iam-service<br/>users · orgs · roles · audit]
  auth --> authdb[(auth_db<br/>credentials · tokens · sessions)]
  iam --> iamdb[(iam_db<br/>users · orgs · roles · audit_logs)]
  auth -.events.-> redis[(Redis Streams)]
  iam -.events.-> redis
  redis -.consumers.-> iam
  redis -.consumers.-> auth
```

## Service responsibilities

### api-gateway
- Single inbound entrypoint behind Caddy.
- Validates JWTs against the JWKS served by `auth-service`.
- Enforces per-route rate limits (Redis sliding window).
- Adds canonical security headers and request IDs.
- Forwards to downstream services with an HMAC-signed envelope carrying the
  resolved `AuthContext`.
- Hosts the public API documentation UIs (Swagger / ReDoc / Scalar).

### auth-service
- Owns credentials, sessions, MFA challenges, OAuth bindings.
- Sole issuer of JWTs (RS256) and refresher of refresh tokens.
- Owns the JWT key lifecycle (RSA keypair rotation every 90 days).
- Publishes auth events (`auth.login_succeeded`, `auth.mfa_failed`, ...).
- Never knows or touches business data — only identity.

### iam-service
- Owns users (profiles), organizations, memberships, roles, permissions, teams.
- Maintains an append-only `audit_logs` table with hash-chained integrity.
- Owns multi-tenant invariants (every domain table carries `organization_id`).
- Publishes IAM events.

## Cross-cutting concerns (libs/osint-common)

| Concern | Module |
|---|---|
| Error envelope | `errors/` |
| Auth context propagation | `auth/` |
| Field encryption / HKDF / timing-safe compare | `crypto/` |
| Inter-service HMAC | `hmac/` |
| SSRF protection | `ssrf/` |
| Password / email validators | `validators/` |
| Paginated lists | `pagination/` |
| Structured logging + PII scrubbing | `logging/` |
| OpenTelemetry traces + Prometheus metrics | `telemetry/` |
| Outbox + Redis Streams publisher | `events/` |
| Authorization checks (RBAC, BOLA, AAL, re-auth) | `authz/` |
| HTTP security headers | `security_headers.py` |

## Data flow — login

```mermaid
sequenceDiagram
  participant U as User
  participant C as Caddy
  participant G as api-gateway
  participant A as auth-service
  participant I as iam-service
  participant R as Redis
  participant D as auth_db

  U->>C: POST /api/v1/auth/login
  C->>G: forward
  G->>R: rate limit check (5/min IP)
  G->>A: HMAC-signed POST /internal/login
  A->>D: lookup credentials (timing-safe)
  A->>D: verify Argon2id hash
  alt MFA enabled
    A->>D: create mfa_challenge
    A-->>U: 202 { mfa_token }
    U->>G: POST /api/v1/auth/mfa/verify
    G->>A: forward
    A->>D: verify code (timing-safe)
  end
  A->>D: create refresh_token + session
  A->>A: sign access_token (RS256, JWKS)
  A-->>U: 200 { access, refresh, aal: AAL2 }
  A->>R: publish auth.login_succeeded
  R->>I: consume → write audit log
```

## Multi-tenancy invariants

1. Every domain table that holds tenant data has `organization_id NOT NULL`.
2. Every repository method that accesses such a table receives `org_id` and
   includes it in the WHERE clause.
3. Cross-org access attempts raise `NotFoundError` (NOT `PermissionDeniedError`)
   to prevent existence-enumeration (API1 BOLA).
4. A test suite (`tests/security/test_multi_tenant_isolation.py`) attempts a
   cross-org probe on every list/get endpoint and asserts 404.

## Reliability patterns

- **Outbox**: domain events are written inside the DB transaction; a background
  worker forwards them to Redis Streams. At-least-once delivery, consumers must
  dedupe by `event_id`.
- **Timeouts**: 30s HTTP timeout; per-DB query timeout 5s.
- **Circuit breakers**: for outbound OSINT requests (Phase 2+).
- **Retries**: idempotent ops only; exponential backoff with jitter.
- **DLQ**: outbox rows that fail to publish N times move to a dead-letter table.

## Future (post Phase 1)

- Add `scanner-service` (OSINT collectors).
- Move to Kubernetes once multi-host horizontal scaling is needed.
- Add WebAuthn (AAL3) and TOTP MFA.
- Migrate from Redis Streams to NATS JetStream if event volume warrants.
