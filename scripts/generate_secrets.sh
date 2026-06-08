#!/usr/bin/env bash
# Generate a development `.env` from `.env.example`, replacing each
# `change-me-*` / `replace-with-*` value with a cryptographically random one.
#
# Re-running overwrites `.env` ONLY if `--force` is passed.
set -euo pipefail

cd "$(dirname "$0")/.."

ENV_FILE=".env"
EXAMPLE_FILE=".env.example"

if [ ! -f "$EXAMPLE_FILE" ]; then
  echo "✗ $EXAMPLE_FILE not found"
  exit 1
fi

if [ -f "$ENV_FILE" ] && [ "${1:-}" != "--force" ]; then
  echo "✓ $ENV_FILE already exists. Pass --force to overwrite."
  exit 0
fi

cp "$EXAMPLE_FILE" "$ENV_FILE"

# Helper: cryptographically random URL-safe base64 (no padding)
gen_b64() { python3 -c "import secrets,base64; print(base64.urlsafe_b64encode(secrets.token_bytes($1)).decode().rstrip('='))"; }

# Replace placeholders with real random values
POSTGRES_SUPERUSER_PASSWORD=$(gen_b64 24)
AUTH_DB_PASSWORD=$(gen_b64 24)
IAM_DB_PASSWORD=$(gen_b64 24)
REDIS_PASSWORD=$(gen_b64 24)
JWT_MASTER_KEY=$(gen_b64 32)
INTER_SERVICE_HMAC_SECRET=$(gen_b64 64)
FIELD_ENCRYPTION_MASTER_KEY=$(gen_b64 32)

# macOS sed needs ''; GNU sed doesn't. Use a portable Python rewrite instead.
python3 - "$ENV_FILE" <<PY
import sys, re
path = sys.argv[1]
with open(path) as f:
    text = f.read()
replacements = {
    'POSTGRES_SUPERUSER_PASSWORD=change-me-dev-only': 'POSTGRES_SUPERUSER_PASSWORD=$POSTGRES_SUPERUSER_PASSWORD',
    'AUTH_DB_PASSWORD=change-me-dev-only':            'AUTH_DB_PASSWORD=$AUTH_DB_PASSWORD',
    'IAM_DB_PASSWORD=change-me-dev-only':             'IAM_DB_PASSWORD=$IAM_DB_PASSWORD',
    'REDIS_PASSWORD=change-me-dev-only':              'REDIS_PASSWORD=$REDIS_PASSWORD',
    'JWT_MASTER_KEY=replace-with-32-bytes-base64':              'JWT_MASTER_KEY=$JWT_MASTER_KEY',
    'INTER_SERVICE_HMAC_SECRET=replace-with-64-bytes-base64':   'INTER_SERVICE_HMAC_SECRET=$INTER_SERVICE_HMAC_SECRET',
    'FIELD_ENCRYPTION_MASTER_KEY=replace-with-32-bytes-base64': 'FIELD_ENCRYPTION_MASTER_KEY=$FIELD_ENCRYPTION_MASTER_KEY',
}
for k, v in replacements.items():
    text = text.replace(k, v)
with open(path, 'w') as f:
    f.write(text)
PY

chmod 600 "$ENV_FILE"

cat <<EOM
✓ Generated $ENV_FILE with random secrets.
  Permissions: 600 (rw-------).
  This file is .gitignore'd. Do NOT commit it.
  Store these credentials in your password manager if you need to restore them.
EOM
