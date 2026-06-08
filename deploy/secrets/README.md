# Secrets directory

This directory holds **environment-specific secrets** that MUST NEVER be committed.

## Layout

| File | Purpose | Source |
|------|---------|--------|
| `staging.env` | All env vars for staging | generated locally, kept in a password manager |
| `production.env` | All env vars for production | fetched from Infisical / Vault at deploy time |
| `dev.env` | Dev-only secrets (≠ `.env`) | regenerated freely with `scripts/generate_secrets.sh` |
| `staging/*.secret` | Per-service Docker secret files | mounted as `/run/secrets/<name>` in containers |
| `production/*.secret` | Per-service production secrets | fetched at deploy time, never written to disk |

## Rules

1. The whole directory is `.gitignore`d. Only `README.md` and `.gitkeep` are tracked.
2. For production: prefer Docker secrets over env vars (env vars leak to `docker inspect` and `/proc`).
3. Rotate JWT signing keys every 90 days (`make rotate-jwt-keys`).
4. Rotate inter-service HMAC secrets every 30 days.
5. Rotate the field-encryption master key annually (requires re-encrypting all fields).

## Recovery

If a secret is leaked:
1. Rotate it immediately in the secrets manager.
2. Run `./deploy/scripts/rotate-secret.sh <name>` to roll services.
3. Revoke any tokens/sessions that may have been issued using the leaked secret.
4. File an incident in `docs/INCIDENT_RESPONSE.md`.
