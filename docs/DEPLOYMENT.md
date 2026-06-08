# Deployment

> Phase 1 ships infra + shared library. Service Docker images are added in
> Phases 2-4. Until then, `make up` boots the infra layer only.

## Three environments, one tool (Docker Compose)

| Env | Compose file | Secrets source | TLS | Debug |
|---|---|---|---|---|
| dev | `deploy/compose/docker-compose.dev.yml` | `.env` (random, regenerable) | Caddy internal CA | yes |
| staging | `deploy/compose/docker-compose.staging.yml` | `deploy/secrets/staging.env` (gitignored) | Caddy Let's Encrypt staging | no |
| prod | `deploy/compose/docker-compose.prod.yml` | Infisical / Vault | Caddy Let's Encrypt | refused if `ENV=production` |

> Kubernetes/Helm are intentionally NOT used in Phase 1. They are added later
> when horizontal scaling across multiple hosts is required. Docker Compose
> with healthchecks + restart policies handles single-host production
> reasonably well up to several thousand users.

## Local dev

```bash
make bootstrap   # one-time: generates .env + installs pre-commit
make up          # boots stack
make migrate     # alembic upgrade head (Phase 2+)
make seed        # seed permissions/roles/admin (Phase 2+)
make logs        # tail logs
make down        # stop (keeps data)
make nuke        # stop + wipe volumes (DESTRUCTIVE)
```

## Staging

```bash
# On the staging host (one-time):
git clone ...
cd osint-platform
./scripts/generate_secrets.sh > deploy/secrets/staging.env
# store deploy/secrets/staging.env in your password manager too
make deploy-staging
```

`deploy/compose/docker-compose.staging.yml` (added with services in Phase 2)
turns on the hardening:
- No bind-mounts of source code (images only).
- Pinned image tags (immutable).
- Resource limits (CPU/mem).
- Read-only root FS.
- Non-root user.
- Healthchecks gating dependencies.
- Logs to file + rotated.
- Caddy with Let's Encrypt staging certs.

## Production

```bash
# On prod host:
./deploy/scripts/deploy-prod.sh
# script fetches secrets from Infisical/Vault, writes ephemeral Docker secrets,
# pulls signed images, runs zero-downtime rolling update (one service at a time
# with healthcheck gates), then deletes the ephemeral secrets.

# Verify:
make verify-deployment ENV=prod
```

Production adds:
- TLS via Let's Encrypt production.
- Backups: `deploy/backup/backup.sh` cron container (Postgres logical + WAL).
- Centralized logs (Loki or provider).
- External Prometheus / Grafana.
- Alertmanager wired to PagerDuty / OpsGenie.

## Network architecture

Three isolated Docker networks (defense in depth):

| Network | Members | Exposes |
|---|---|---|
| `public` | Caddy ONLY | 80/443 |
| `app` | Caddy + api-gateway + auth + iam + mailhog + observability | internal |
| `data` | postgres + redis + app services | internal-only (`internal: true`) |

Postgres and Redis have NO ports published — only the `app` network can reach
them, and only through their internal service names.

## Rollback

```bash
# List recent tagged releases
git tag --sort=-creatordate | head

# Roll back to a specific tag
make rollback to=v1.2.3
```

`rollback.sh` re-pulls the images for that tag and restarts services. If a DB
migration is involved, you must `alembic downgrade` manually before rolling
back the service image.

## Backups

```bash
./deploy/backup/backup.sh
# - pg_dump of auth_db and iam_db
# - encrypts with the field-encryption master key
# - rsyncs to off-host storage (S3 / B2 / Borg)
# - rotates: 7 daily, 4 weekly, 12 monthly
```

Restore drill MUST be run quarterly. See [INCIDENT_RESPONSE.md](INCIDENT_RESPONSE.md).
