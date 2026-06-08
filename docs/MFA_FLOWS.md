# MFA flows

## Phase 1: email OOB (NIST §5.1.3)

### Activation

```
POST /api/v1/auth/mfa/enable
  → user must be authenticated AAL1
  → generate 6-digit code, bcrypt hash, store mfa_challenge purpose='setup'
  → email code (10min TTL)
  → 202 { setup_token }

POST /api/v1/auth/mfa/enable/confirm { setup_token, code }
  → verify, mark mfa_enabled=true, mfa_method='email'
  → audit log + outbox
  → 204
```

### Login challenge

See [AUTH_FLOWS.md §4](AUTH_FLOWS.md#4-mfa-verify-email-oob).

### Deactivation

```
POST /api/v1/auth/mfa/disable
  → require recent full auth (NIST §7.2)
  → if org enforces MFA: 403
  → unset mfa_enabled, send confirmation email
  → audit + outbox
  → 204
```

## Phase 2: TOTP (NIST §5.1.4)

- RFC 6238 TOTP with `pyotp`.
- Secret 160 bits, encrypted at rest (AES-GCM).
- QR code shown ONCE at setup; user copies it to authenticator app.
- 6 digits, 30-second window, ±1 step drift tolerance.

## Phase 2: WebAuthn passkeys (NIST §5.1.7 — AAL3)

- `webauthn` Python library.
- ES256 / RS256 attestation accepted.
- User-verifying authenticator required for AAL3.
- Resident keys preferred (passkey flow).

## Backup codes

Generated at MFA setup, hashed (bcrypt), 8 codes. Each is single-use.

```
GET /api/v1/auth/mfa/backup-codes  → returns codes ONCE (regenerate replaces all)
```

## Rate limits & lockout

| Event | Limit | Action |
|---|---|---|
| `mfa/verify` attempts per challenge | 5 | challenge invalidated |
| `mfa/verify` attempts per user / 10 min | 5 | user temporarily locked |
| `mfa/enable` attempts per IP / hour | 3 | rate limit |

## Recovery

Lost device + no backup codes → contact support → manual identity verification
→ admin issues a one-time `mfa_recovery_token` (audit-logged at SEV2).
