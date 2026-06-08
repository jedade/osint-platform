# OSINT Platform — operator entrypoint
# Conventions: targets are lowercase-with-dashes; help is auto-generated.

.DEFAULT_GOAL := help
SHELL         := /usr/bin/env bash
.SHELLFLAGS   := -eu -o pipefail -c

COMPOSE_DEV     := docker compose -f deploy/compose/docker-compose.dev.yml --env-file .env
COMPOSE_STAGING := docker compose -f deploy/compose/docker-compose.staging.yml --env-file deploy/secrets/staging.env
COMPOSE_PROD    := docker compose -f deploy/compose/docker-compose.prod.yml

##@ Help
.PHONY: help
help: ## Show this help
	@awk 'BEGIN {FS = ":.*##"; printf "\nUsage:\n  make \033[36m<target>\033[0m\n"} \
	  /^[a-zA-Z_0-9-]+:.*?##/ { printf "  \033[36m%-22s\033[0m %s\n", $$1, $$2 } \
	  /^##@/ { printf "\n\033[1m%s\033[0m\n", substr($$0, 5) } ' $(MAKEFILE_LIST)

##@ Setup
.PHONY: bootstrap
bootstrap: ## Generate local secrets + install pre-commit hooks
	@./scripts/generate_secrets.sh
	@uv sync
	@uv run pre-commit install
	@uv run pre-commit install --hook-type commit-msg
	@echo "Bootstrap complete. Run 'make up' next."

.PHONY: install
install: ## Sync workspace dependencies via uv
	uv sync

##@ Dev stack
.PHONY: up
up: ## Boot the FULL stack (frontend + api-gateway + auth + iam + DB + observability)
	$(COMPOSE_DEV) up -d --build --remove-orphans
	@echo
	@echo "Stack up. Open:"
	@echo "  https://localhost            — SPA (React frontend)"
	@echo "  https://localhost/api/scalar — API documentation"
	@echo "  http://localhost:8025        — MailHog (emails captured here in dev)"
	@echo "  http://localhost:3001        — Grafana (admin / admin)"

.PHONY: rebuild-frontend
rebuild-frontend: ## Rebuild only the frontend container (after editing src/)
	$(COMPOSE_DEV) up -d --build frontend

.PHONY: down
down: ## Stop the dev stack
	$(COMPOSE_DEV) down

.PHONY: nuke
nuke: ## Stop dev stack AND remove volumes (DESTRUCTIVE)
	$(COMPOSE_DEV) down -v --remove-orphans

.PHONY: logs
logs: ## Tail all dev logs
	$(COMPOSE_DEV) logs -f --tail=200

.PHONY: ps
ps: ## Show running containers
	$(COMPOSE_DEV) ps

.PHONY: restart
restart: ## Restart a service (use: make restart svc=auth-service)
	$(COMPOSE_DEV) restart $(svc)

##@ Database
.PHONY: migrate
migrate: ## Run all alembic migrations + bootstrap the JWT signing key
	@for svc in auth-service iam-service osint-orchestrator; do \
	  echo "→ Migrating $$svc"; \
	  $(COMPOSE_DEV) exec $$svc alembic upgrade head; \
	done
	@echo "→ Bootstrapping JWT signing key (idempotent)"
	@$(COMPOSE_DEV) exec auth-service python -m auth_service.scripts.bootstrap_jwt_key
	@echo "→ Seeding OSINT engines catalogue (idempotent)"
	@$(COMPOSE_DEV) exec osint-orchestrator python -m osint_orchestrator.scripts.seed_engines

.PHONY: migrate-create
migrate-create: ## Create a new alembic revision (use: make migrate-create svc=auth-service msg="add column")
	$(COMPOSE_DEV) exec $(svc) alembic revision --autogenerate -m "$(msg)"

.PHONY: seed
seed: ## Seed permissions, system roles, and (optionally) the platform admin
	$(COMPOSE_DEV) exec iam-service python -m iam_service.scripts.seed_permissions
	$(COMPOSE_DEV) exec iam-service python -m iam_service.scripts.seed_roles
	@if [ -n "$$PLATFORM_ADMIN_EMAIL" ]; then \
	  $(COMPOSE_DEV) exec -e PLATFORM_ADMIN_EMAIL=$$PLATFORM_ADMIN_EMAIL iam-service python -m iam_service.scripts.seed_platform_admin; \
	else \
	  echo "→ PLATFORM_ADMIN_EMAIL not set; skipping platform-admin bootstrap"; \
	fi

##@ Janitors
.PHONY: purge-unverified
purge-unverified: ## Hard-delete credentials whose email was never verified within UNVERIFIED_TTL_DAYS
	$(COMPOSE_DEV) exec auth-service python -m auth_service.scripts.purge_unverified

##@ Keys
.PHONY: generate-jwt-keys
generate-jwt-keys: ## Generate initial RS256 JWT keypair
	uv run python scripts/generate_jwt_keys.py

.PHONY: rotate-jwt-keys
rotate-jwt-keys: ## Rotate the JWT signing key (keeps old key 30 days for validation)
	$(COMPOSE_DEV) exec auth-service python -m auth_service.scripts.rotate_jwt_keys

##@ Tests
.PHONY: test
test: ## Run unit + integration tests for all services
	uv run pytest -v

.PHONY: test-fast
test-fast: ## Run unit tests only (no testcontainers)
	uv run pytest -v -m "not integration and not slow"

.PHONY: test-security
test-security: ## Run security regression tests (BOLA, BOPLA, SSRF, injection)
	uv run pytest -v -m security

.PHONY: test-compliance
test-compliance: ## Run ASVS / NIST / OWASP compliance verification tests
	uv run pytest -v tests/compliance/

.PHONY: test-integration
test-integration: ## Run integration tests (needs Docker for testcontainers)
	uv run pytest -v -m integration

.PHONY: verify-end-to-end
verify-end-to-end: ## Boot the full stack + run a complete onboarding+attack scenario
	./scripts/verify_end_to_end.sh

.PHONY: verify-end-to-end-keep
verify-end-to-end-keep: ## Same as verify-end-to-end but keep the stack running
	./scripts/verify_end_to_end.sh --keep

.PHONY: test-ui
test-ui: ## Run Playwright UI smoke tests against the running dev stack
	cd tests/e2e-playwright && npm ci && npm run install-browsers && npm test

.PHONY: test-ui-headed
test-ui-headed: ## Same as test-ui but with a visible browser
	cd tests/e2e-playwright && npm run test:headed

##@ Quality
.PHONY: lint
lint: ## Run all linters (ruff, mypy)
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy libs services

.PHONY: format
format: ## Auto-format code
	uv run ruff format .
	uv run ruff check --fix .

.PHONY: security-scan
security-scan: ## Run bandit + pip-audit + safety locally
	uv run bandit -r libs services -c pyproject.toml
	uv run pip-audit
	uv run safety check

.PHONY: pre-commit
pre-commit: ## Run all pre-commit hooks on all files
	uv run pre-commit run --all-files

##@ API contracts
.PHONY: export-openapi
export-openapi: ## Export OpenAPI specs for all services to api-contracts/openapi/
	@for svc in api-gateway auth-service iam-service; do \
	  echo "→ Exporting $$svc"; \
	  $(COMPOSE_DEV) exec $$svc uv run python -m scripts.export_openapi > api-contracts/openapi/$$svc.yaml; \
	done

##@ Deploy
.PHONY: deploy-staging
deploy-staging: ## Deploy to staging (docker compose)
	./deploy/scripts/deploy-staging.sh

.PHONY: deploy-prod
deploy-prod: ## Deploy to production (requires Vault/Infisical auth)
	./deploy/scripts/deploy-prod.sh

.PHONY: rollback
rollback: ## Rollback last production deploy (use: make rollback to=v1.2.3)
	./deploy/scripts/rollback.sh $(to)

##@ Maintenance
.PHONY: backup
backup: ## Backup all databases
	./deploy/backup/backup.sh

.PHONY: shell
shell: ## Open a shell in a service container (use: make shell svc=auth-service)
	$(COMPOSE_DEV) exec $(svc) /bin/bash

.PHONY: psql
psql: ## Open psql in the postgres container (use: make psql db=auth_db)
	$(COMPOSE_DEV) exec postgres psql -U postgres -d $(db)

.PHONY: redis-cli
redis-cli: ## Open redis-cli
	$(COMPOSE_DEV) exec redis redis-cli -a $${REDIS_PASSWORD}
