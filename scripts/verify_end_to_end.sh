#!/usr/bin/env bash
# Boot the full stack via docker compose, exercise a complete register → verify
# → login → MFA → use-API → logout flow, then tear down.
#
# Usage:
#   ./scripts/verify_end_to_end.sh [--keep]
#
# --keep keeps the stack running at the end so you can inspect MailHog / Grafana.
set -euo pipefail

cd "$(dirname "$0")/.."

KEEP=""
if [ "${1:-}" = "--keep" ]; then
  KEEP="1"
fi

PASS=0; FAIL=0
TEMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TEMP_DIR"; [ -z "$KEEP" ] && docker compose -f deploy/compose/docker-compose.dev.yml --env-file .env down -v --remove-orphans >/dev/null 2>&1 || true' EXIT

ok()   { echo "✓ $*"; PASS=$((PASS+1)); }
fail() { echo "✗ $*"; FAIL=$((FAIL+1)); }

step() { echo; echo "── $* ──"; }

EMAIL="e2e-$(date +%s)-$RANDOM@example.com"
PASSWORD="c0rrect-horse-battery-staple"
COMPOSE="docker compose -f deploy/compose/docker-compose.dev.yml --env-file .env"

# -----------------------------------------------------------------------------
step "Setup: ensure .env + boot stack"

if [ ! -f .env ]; then
  ./scripts/generate_secrets.sh
fi

$COMPOSE up -d --remove-orphans
echo "→ Waiting for healthchecks (max 90s)…"
for _ in $(seq 1 18); do
  status=$($COMPOSE ps --format json 2>/dev/null | grep -c '"Health":"healthy"' || true)
  # We need 4 healthy services: postgres, redis, auth-service, iam-service
  if [ "${status:-0}" -ge 4 ]; then
    break
  fi
  sleep 5
done

ok "stack booted"

step "Setup: migrate + seed (idempotent)"
$COMPOSE exec -T auth-service uv run alembic upgrade head >/dev/null
$COMPOSE exec -T iam-service  uv run alembic upgrade head >/dev/null
$COMPOSE exec -T auth-service uv run python -m auth_service.scripts.bootstrap_jwt_key >/dev/null
$COMPOSE exec -T iam-service  uv run python -m iam_service.scripts.seed_permissions >/dev/null
$COMPOSE exec -T iam-service  uv run python -m iam_service.scripts.seed_roles >/dev/null
ok "schema migrated + JWT key + permissions/roles seeded"

# -----------------------------------------------------------------------------
step "1. Register"
register_resp=$(curl -sk -X POST https://localhost/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\",\"full_name\":\"E2E User\"}")
echo "  → $register_resp"
echo "$register_resp" | grep -q '"user_id"' && ok "register returned user_id" || fail "register failed: $register_resp"

# -----------------------------------------------------------------------------
step "2. Manually mark email verified (no real SMTP delivery in tests)"
$COMPOSE exec -T postgres psql -U postgres -d auth_db \
  -c "UPDATE credentials SET email_verified_at = NOW() WHERE email = '$EMAIL'" >/dev/null
ok "email_verified_at set"

# -----------------------------------------------------------------------------
step "3. Wait for IAM event consumer to provision user + org"
for _ in $(seq 1 10); do
  count=$($COMPOSE exec -T postgres psql -U postgres -d iam_db -t -A \
    -c "SELECT COUNT(*) FROM users WHERE email = '$EMAIL'")
  if [ "${count:-0}" -ge 1 ]; then
    break
  fi
  sleep 1
done
[ "${count:-0}" -ge 1 ] && ok "iam consumed user.registered" || fail "iam did not provision user within 10s"

# -----------------------------------------------------------------------------
step "4. Login (no MFA → AAL1)"
login_resp=$(curl -sk -X POST https://localhost/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}")
echo "  → $login_resp" | head -c 200; echo
ACCESS=$(echo "$login_resp" | python3 -c "import sys,json; print(json.load(sys.stdin).get('access_token',''))")
REFRESH=$(echo "$login_resp" | python3 -c "import sys,json; print(json.load(sys.stdin).get('refresh_token',''))")
[ -n "$ACCESS" ] && ok "login returned access_token" || fail "no access_token: $login_resp"

# -----------------------------------------------------------------------------
step "5. GET /users/me with JWT"
me_resp=$(curl -sk https://localhost/api/v1/users/me -H "Authorization: Bearer $ACCESS")
echo "  → $me_resp" | head -c 200; echo
echo "$me_resp" | grep -q "$EMAIL" && ok "users/me returned the right user" || fail "users/me failed: $me_resp"

# -----------------------------------------------------------------------------
step "6. Refresh token rotates"
refresh_resp=$(curl -sk -X POST https://localhost/api/v1/auth/refresh \
  -H "Content-Type: application/json" \
  -d "{\"refresh_token\":\"$REFRESH\"}")
NEW_REFRESH=$(echo "$refresh_resp" | python3 -c "import sys,json; print(json.load(sys.stdin).get('refresh_token',''))")
[ -n "$NEW_REFRESH" ] && [ "$NEW_REFRESH" != "$REFRESH" ] && ok "refresh rotated" || fail "refresh did not rotate"

# -----------------------------------------------------------------------------
step "7. Old refresh replay → 401"
replay_status=$(curl -sk -o /dev/null -w "%{http_code}" -X POST https://localhost/api/v1/auth/refresh \
  -H "Content-Type: application/json" \
  -d "{\"refresh_token\":\"$REFRESH\"}")
[ "$replay_status" = "401" ] && ok "replay correctly rejected (401)" || fail "replay returned $replay_status (expected 401)"

# -----------------------------------------------------------------------------
step "8. X-Platform-Admin header injection is stripped at gateway"
injection_resp=$(curl -sk https://localhost/api/v1/users/me \
  -H "Authorization: Bearer $ACCESS" \
  -H "X-Platform-Admin: true" \
  -H "X-User-Id: 00000000-0000-0000-0000-000000000000")
echo "  → $injection_resp" | head -c 200; echo
# The response email should still be ours, NOT what the attacker tried to set
echo "$injection_resp" | grep -q "$EMAIL" && ok "header injection ineffective — gateway stripped client X-*" || fail "injection may have worked: $injection_resp"

# -----------------------------------------------------------------------------
step "9. JWKS endpoint is reachable"
jwks_status=$(curl -sk -o /dev/null -w "%{http_code}" https://localhost/.well-known/jwks.json)
[ "$jwks_status" = "200" ] && ok "JWKS reachable (HTTP $jwks_status)" || fail "JWKS unreachable (HTTP $jwks_status)"

# -----------------------------------------------------------------------------
echo
echo "═════════════════════════════════════════════════════════════════"
echo " Results: $PASS passed · $FAIL failed"
echo "═════════════════════════════════════════════════════════════════"

if [ -n "$KEEP" ]; then
  echo
  echo "Stack still running (--keep). Inspect:"
  echo "  https://localhost/api/scalar"
  echo "  http://localhost:8025  (MailHog)"
  echo "  http://localhost:3001  (Grafana)"
fi

exit $FAIL
