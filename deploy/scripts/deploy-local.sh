#!/usr/bin/env bash
# Local dev bootstrap. Idempotent — safe to re-run.
set -euo pipefail

cd "$(dirname "$0")/../.."

if [ ! -f .env ]; then
  echo "→ No .env found, generating one with random secrets..."
  ./scripts/generate_secrets.sh
fi

echo "→ Booting full stack..."
docker compose -f deploy/compose/docker-compose.dev.yml --env-file .env up -d --build --remove-orphans

echo "→ Waiting for healthchecks..."
sleep 5
docker compose -f deploy/compose/docker-compose.dev.yml --env-file .env ps

cat <<'EOM'

Stack up. Endpoints:
  https://localhost            - React SPA + API (behind Caddy)
  https://localhost/api/scalar - Aggregated API docs
  http://localhost:8025        - MailHog (captured emails)
  http://localhost:9090        - Prometheus
  http://localhost:3001        - Grafana (admin / admin)
  http://localhost:16686       - Jaeger (traces)

Note: HTTPS uses Caddy's internal CA. First visit will show a cert warning.
EOM
