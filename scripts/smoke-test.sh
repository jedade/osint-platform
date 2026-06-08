#!/usr/bin/env bash
# Vérification minimale post-déploiement : le site répond-il en 200 ?
# Usage : bash scripts/smoke-test.sh https://exemple.com
set -euo pipefail

URL="${1:?Donne l'URL à tester}"

echo "Smoke test sur $URL ..."
code=$(curl -s -o /dev/null -w "%{http_code}" --max-time 15 "$URL")

if [ "$code" -ne 200 ]; then
  echo "ÉCHEC : $URL a répondu $code (attendu 200)" >&2
  exit 1
fi

echo "OK : $URL répond 200."
# Ajoute ici des checks plus utiles : endpoint /health, présence d'un
# élément clé dans le HTML, latence, etc.
