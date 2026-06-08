# Contexte projet (lu automatiquement par Claude Code)

> Plateforme OSINT security-first (SaaS + self-hosted, AGPL-3.0).
> Monorepo : backend microservices Python (FastAPI) + frontend React, orchestré
> par Docker Compose derrière Caddy. Phase 1 : api-gateway + auth-service + iam-service
> (+ osint-orchestrator). `make` est le point d'entrée opérateur de référence.

## Stack
- **Front** : React 18 + Vite + TypeScript (router: react-router-dom, state: zustand) — dossier `frontend/`, package manager **npm**
- **Back/API** : Python 3.12 + FastAPI + Uvicorn, microservices (`services/api-gateway`, `services/auth-service`, `services/iam-service`, `services/osint-orchestrator`) — workspace **uv**, code partagé dans `libs/osint-common`
- **Données** : PostgreSQL (un schéma par service) via SQLAlchemy 2 async + asyncpg, migrations Alembic ; Redis (cache, rate-limit, queue)
- **Auth** : JWT RS256 (pyjwt), Argon2/bcrypt (passlib), authlib
- **Reverse proxy** : Caddy (TLS, HSTS, security headers)
- **Observabilité** : structlog, Grafana, Jaeger ; MailHog pour les emails en dev
- **Hébergement** : Docker Compose (dev / staging / prod), secrets via Vault/Infisical en prod

## Commandes essentielles
> Backend = via `make`/`uv` à la racine. Frontend = via `npm` dans `frontend/`.

### Stack & setup
- Bootstrap (secrets + hooks + deps) : `make bootstrap`
- Installer deps backend : `make install` (= `uv sync`)
- Booter la stack complète : `make up`  ·  arrêter : `make down`  ·  reset volumes : `make nuke`
- Migrations + seed : `make migrate` puis `make seed`

### Backend (Python / uv)
- Lint : `make lint` (= `uv run ruff check .` + `ruff format --check .` + `uv run mypy libs services`)
- Format : `make format`
- Tests (unit + intégration) : `make test` (= `uv run pytest -v`)
- Tests rapides (sans testcontainers) : `make test-fast`
- Tests sécurité : `make test-security`  ·  conformité : `make test-compliance`  ·  intégration : `make test-integration`
- Scan sécurité : `make security-scan` (bandit + pip-audit + safety)

### Frontend (React / npm, dans `frontend/`)
- Installer : `npm ci`
- Dev : `npm run dev`
- Lint : `npm run lint` (eslint)
- Typecheck : `npm run typecheck` (= `tsc --noEmit`)
- Build : `npm run build` (= `tsc -b && vite build`)

### Tests E2E
- E2E API/scénario complet : `make verify-end-to-end`
- E2E UI Playwright : `make test-ui` (stack dev requise)

## Conventions
- **Commits conventionnels** (`feat:`, `fix:`, `chore:`…) — vérifié par un hook commit-msg pre-commit
- Python : `ruff` (line-length 100, double quotes) + `mypy --strict` ; pas de `print` en prod ; pathlib ; pas de code commenté mort
- TypeScript : pas de `any` ; composants PascalCase, hooks `use*`
- Tout endpoint FastAPI valide ses entrées avec Pydantic v2
- Compliance référencée dans les commits/PR (OWASP ASVS L2, NIST 800-63B AAL2, OWASP API/Top 10, CWE Top 25) — voir `docs/COMPLIANCE.md`

## Règles pour les agents
- Toujours lancer lint + typecheck + tests avant de proposer un commit (backend : `make lint` + `make test-fast` ; frontend : `npm run lint && npm run typecheck`).
- Ne jamais committer de secret. Les clés vont dans des variables d'environnement (`.env`, non commité ; voir `.env.example`). Les clés JWT se génèrent via `make generate-jwt-keys`.
- Ne jamais merger en prod sans validation humaine.
- Pour une nouvelle feature : passer par le sous-agent `test-runner` pour la couverture, et `code-reviewer` avant commit.
- Migrations DB **uniquement** via Alembic : `make migrate-create svc=<service> msg="..."` puis `make migrate`.
- Modifications sensibles à la sécurité : lancer `make test-security` et `make security-scan`.

## Pièges connus
- Le frontend utilise **npm** (`package-lock.json`), pas pnpm/yarn — ne pas mélanger.
- `aiosmtplib` est utilisé en direct : `fastapi-mail` est cassé sous Pydantic v2, ne pas l'introduire.
- La racine du repo est un **workspace uv Python** : il n'y a pas de `package.json` à la racine (le JS vit dans `frontend/` et `tests/e2e-playwright/`).
- Le Caddy de dev utilise un cert self-signed : accepter l'avertissement navigateur au premier accès.
- Trois réseaux Docker isolés (`public`, `app`, `data`) — least-privilege ; en tenir compte pour la connectivité inter-services.
