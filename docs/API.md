# API guide

The OSINT Platform API is documented in three UIs:

| UI | URL | When to use |
|---|---|---|
| **Scalar** | `/api/scalar` | day-to-day reading + try-it (recommended) |
| **Swagger UI** | `/api/docs` | interactive testing with persistent auth |
| **ReDoc** | `/api/redoc` | static reading, design-oriented |

All three are generated from the SAME OpenAPI 3.1 spec (`/api/openapi.json`).

## Authentication

All endpoints under `/api/v1/...` (except `/auth/register`, `/auth/login`,
`/auth/oauth/...`, `/.well-known/jwks.json` and `/health`) require a bearer
JWT.

```http
Authorization: Bearer <access_token>
```

Access tokens last 15 minutes. Refresh with `POST /api/v1/auth/refresh`.

## Versioning

- Every URL starts with `/api/v1/`.
- Breaking changes require a new version path.
- Deprecated endpoints return a `Sunset` header:
  ```
  Sunset: Wed, 11 Nov 2026 00:00:00 GMT
  Deprecation: true
  Link: </api/v2/...>; rel="successor-version"
  ```

## Pagination

Every list endpoint accepts:
- `limit` (default 20, max 100)
- `offset` (default 0, max 10 000)

Response envelope:
```json
{
  "items": [ /* ... */ ],
  "total": 187,
  "limit": 20,
  "offset": 40
}
```

## Error envelope

All errors share this shape:
```json
{
  "error": {
    "code": "INVALID_CREDENTIALS",
    "message": "Invalid email or password",
    "details": {},
    "request_id": "550e8400-e29b-41d4-a716-446655440000",
    "timestamp": "2026-05-25T12:34:56Z",
    "docs_url": "https://docs.osint-platform.com/errors/INVALID_CREDENTIALS"
  }
}
```

### Error codes

| Code | HTTP | Meaning |
|---|---|---|
| `VALIDATION_ERROR` | 400 | Request body failed validation |
| `WEAK_PASSWORD` | 400 | Password fails NIST 800-63B policy |
| `BREACHED_PASSWORD` | 400 | Password found in breach corpus (HIBP) |
| `INVALID_CREDENTIALS` | 401 | Wrong email/password (generic — same as user-not-found) |
| `EMAIL_NOT_VERIFIED` | 401 | Account exists but email is unverified |
| `INVALID_TOKEN` | 401 | JWT failed signature / claims check |
| `EXPIRED_TOKEN` | 401 | JWT past `exp` |
| `REVOKED_TOKEN` | 401 | JWT `jti` in blacklist |
| `MFA_REQUIRED` | 401 | Login requires MFA — call `/auth/mfa/verify` next |
| `MFA_INVALID` | 401 | Bad / expired / exhausted MFA code |
| `REAUTH_REQUIRED` | 401 | Session > 12h old for this sensitive op (NIST §7.2) |
| `PERMISSION_DENIED` | 403 | Authenticated but lacks permission |
| `INSUFFICIENT_AAL` | 403 | Action requires a higher AAL |
| `NOT_FOUND` | 404 | Resource not found (also used for cross-org access — BOLA mitigation) |
| `CONFLICT` | 409 | State conflict (e.g. email already used) |
| `EMAIL_ALREADY_USED` | 409 | Registration with a taken email |
| `BUSINESS_RULE_VIOLATED` | 422 | Business invariant failed |
| `ACCOUNT_LOCKED` | 423 | Too many failed logins — locked temporarily |
| `RATE_LIMITED` | 429 | Slow down. See `Retry-After` header. |
| `SERVICE_UNAVAILABLE` | 503 | Transient — retry with backoff |
| `INTERNAL_ERROR` | 500 | Something broke. Includes `request_id` for support. |

## Rate limits

| Endpoint | Limit |
|---|---|
| `POST /auth/login` | 5 / min per IP, 10 / hour per email |
| `POST /auth/register` | 3 / hour per IP |
| `POST /auth/mfa/verify` | 5 / 10 min per user |
| `POST /auth/password/reset/request` | 3 / hour per email |
| `POST /auth/refresh` | 60 / min per user |
| Authenticated endpoints (general) | 1000 / hour per user |
| Platform admin endpoints | 5000 / hour per user |

When throttled, response is `429` with:
```
Retry-After: <seconds>
```

## Idempotency

Mutating endpoints (POST/PUT/PATCH) accept an `Idempotency-Key` header (UUID).
The response of the first call is cached for 24h; subsequent calls with the
same key return the cached response.

## Bruno collections

Importable testable collections live at
[`api-contracts/bruno/osint-platform/`](../api-contracts/bruno/osint-platform/).

Open in [Bruno](https://www.usebruno.com/), pick the `local` environment,
and run the `99-scenarios/full-onboarding` flow to test the whole stack.
