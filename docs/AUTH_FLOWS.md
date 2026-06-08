# Authentication flows

> Phase 2 wires these flows into actual endpoints. This doc is the spec.

## 1. Registration (email/password)

```mermaid
sequenceDiagram
  participant U as User
  participant G as api-gateway
  participant A as auth-service
  participant I as iam-service
  participant M as Mailer
  U->>G: POST /api/v1/auth/register {email,password,full_name}
  G->>A: forward (HMAC)
  A->>A: validate password (NIST §5.1.1.2 + HIBP)
  A->>A: check email not already used (timing-safe)
  A->>A: Argon2id hash password
  A->>I: create user + personal org + owner role (HMAC)
  A->>A: insert credentials, generate email_verification token
  A->>M: send verification email
  A->>A: outbox event user.registered
  A-->>U: 201 { user_id, message }
  Note over U: NO access token issued — email not verified yet
```

## 2. Email verification

```
GET /api/v1/auth/verify-email?token=<32B-urlsafe>
  → mark credentials.email_verified_at = NOW
  → revoke token (used_at = NOW)
  → outbox: user.email_verified
  → 200 { verified: true }
```

## 3. Login (no MFA)

```mermaid
sequenceDiagram
  participant U as User
  participant G as api-gateway
  participant A as auth-service
  U->>G: POST /api/v1/auth/login {email,password}
  G->>G: rate limit (5/min IP, 10/h email)
  G->>A: forward (HMAC)
  A->>A: lookup credentials (timing-safe)
  A->>A: check is_locked + locked_until
  A->>A: check email_verified_at
  A->>A: verify Argon2id (timing-safe)
  alt MFA disabled
    A->>A: create refresh_token + active_session
    A->>A: sign access_token (RS256, AAL1)
    A-->>U: 200 { access_token, refresh_token, aal: AAL1 }
  else MFA enabled or org enforces MFA
    A->>A: create mfa_challenge (code, bcrypt hash, 10min TTL)
    A->>Mailer: send 6-digit code email
    A-->>U: 202 { mfa_required: true, mfa_token } (no access yet)
  end
```

## 4. MFA verify (email OOB)

```
POST /api/v1/auth/mfa/verify { mfa_token, code }

  1. Validate mfa_token signature + exp + purpose='login'
  2. Load mfa_challenge by id, check expires_at + not consumed
  3. Check attempts < max_attempts (5)
  4. bcrypt verify code (timing-safe)
     - fail → attempts++, 401
     - succeed → mark consumed_at = NOW
  5. Create refresh_token + active_session (aal: AAL2)
  6. Sign access_token (AAL2, amr: [pwd, otp])
  7. Update last_full_auth_at = NOW
  8. Outbox: auth.mfa_succeeded
  9. 200 { access_token, refresh_token, aal: AAL2 }
```

## 5. Token refresh (with rotation)

```
POST /api/v1/auth/refresh { refresh_token }

  1. Hash refresh_token (sha256_hex), lookup row
  2. If row.revoked_at: revoke ENTIRE family (replay detected!), 401
  3. If row.expires_at < now: 401
  4. Issue NEW refresh_token (same family_id), set replaced_by_id
  5. Revoke OLD refresh_token (revoked_at = NOW)
  6. Sign new access_token (same claims, fresh exp)
  7. Return { access_token, refresh_token (NEW), aal }
```

The rotation chain detects refresh-token theft: if an attacker steals a refresh
token and uses it, the legitimate client's next refresh will be rejected, and
the whole family (= every refresh token derived from the original login) is
revoked.

## 6. Reauthentication (NIST §7.2)

For actions like "delete organization", "change password", "rotate JWT keys":
- If `last_full_auth_at` within 12h → proceed.
- Otherwise → return 401 with `code: REAUTH_REQUIRED` and a short-lived
  `reauth_token`.
- Client calls `POST /api/v1/auth/reauth` with password (and MFA code if MFA
  enabled). On success, `last_full_auth_at` is bumped and the client retries
  the original action.

## 7. OAuth (Google / Microsoft / GitHub)

```mermaid
sequenceDiagram
  participant U as User (Browser)
  participant G as api-gateway
  participant A as auth-service
  participant P as Provider (Google)
  U->>G: GET /api/v1/auth/oauth/google/start
  G->>A: forward
  A->>A: generate state (32B), nonce, PKCE verifier (43-128B)
  A->>A: store hashes in Redis (5min TTL)
  A-->>U: 302 to provider's authorize URL with code_challenge=S256
  U->>P: login + consent
  P-->>U: 302 to /api/v1/auth/oauth/google/callback?code=...&state=...
  U->>G: callback
  G->>A: forward
  A->>A: validate state (timing-safe), one-time use
  A->>P: POST /token (code, code_verifier)
  P-->>A: { access_token, id_token }
  A->>A: validate id_token (signature, iss, aud, nonce, exp)
  A->>A: require email_verified=true from provider
  alt new user
    A->>I: create user + personal org + owner role
  else existing user with same email_verified
    A->>A: link oauth_account if not yet linked
  else email exists but unverified → REFUSE (anti-takeover)
    A-->>U: 409 Conflict
  end
  A->>A: issue access + refresh (aal: AAL1 or AAL2 per provider claims)
  A-->>U: 302 to app with tokens (or cookies, in Phase 2 decision)
```

## 8. Password reset

```
POST /api/v1/auth/password/reset/request { email }
  → ALWAYS return 200 (anti-enumeration), even if email not found
  → If found AND verified: generate 32B token, hash, store, email link
  → Rate limit 3/h per email

POST /api/v1/auth/password/reset/confirm { token, new_password }
  → Validate token (sha256 lookup, expires, not used)
  → Re-validate new password against NIST policy + HIBP
  → Hash with Argon2id, update credentials
  → Revoke ALL refresh tokens for this user (force re-login everywhere)
  → mark password_reset.used_at = NOW
  → audit log + outbox user.password_changed
  → 200 { ok }
```

## 9. Logout

```
POST /api/v1/auth/logout
  → Revoke current refresh_token (and chain forward)
  → Add JTI of current access_token to Redis blacklist (TTL = remaining exp)
  → Terminate active_session
  → audit log + outbox auth.session_terminated
  → 204 No Content

POST /api/v1/auth/logout-all
  → Revoke ALL refresh_tokens for this user
  → Blacklist all currently-valid JTIs
  → 204
```
