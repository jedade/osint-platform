# Déploiement production (100 % free tier)

Architecture cible :

```
   Utilisateur
       │  https://mon-site.netlify.app
       ▼
   ┌─────────┐   /api/*  (proxy first-party, status 200)
   │ Netlify │ ───────────────┐
   │  (SPA)  │                 ▼
   └─────────┘        https://api.mondomaine.com
                              │
                       ┌──────▼──────┐
                       │   Caddy     │  TLS Let's Encrypt
                       │  (VM free)  │
                       └──────┬──────┘
                       api-gateway → auth / iam / orchestrator
                              └─ postgres + redis
```

- **Frontend** → Netlify (gratuit).
- **Backend** → 1 VM "always free" exécutant `docker-compose.prod.yml`.

> **Pourquoi une VM et pas un PaaS ?** Render/Railway/Fly font dormir les services
> gratuits ou expirent la base Postgres. Une VM *always free* héberge toute
> l'architecture compose telle quelle, sans réécriture. La plus généreuse :
> **Oracle Cloud Always Free** (4 vCPU ARM / 24 Go RAM à vie). Alternatives :
> Google Cloud e2-micro free, AWS free tier (12 mois seulement).

---

## 1. Préparer la VM (one-time)

Sur une VM Ubuntu 22.04+ (ARM ou x86) :

```bash
# Docker + compose plugin
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER && newgrp docker

# Cloner le repo
git clone https://github.com/jedade/osint-platform.git ~/osint-platform
cd ~/osint-platform

# Générer les secrets puis compléter les valeurs PROD
./scripts/generate_secrets.sh        # crée .env avec des secrets aléatoires
nano .env                            # renseigner les variables prod ci-dessous
```

Variables **prod** à renseigner dans `~/osint-platform/.env` :

| Variable | Exemple | Rôle |
|---|---|---|
| `ENV` | `production` | bascule le mode |
| `ENABLE_DOCS` | `false` | désactive Swagger en prod |
| `LOG_LEVEL` | `INFO` | |
| `API_DOMAIN` | `api.mondomaine.com` | TLS Caddy + issuer JWT |
| `ACME_EMAIL` | `ops@mondomaine.com` | Let's Encrypt |
| `PUBLIC_APP_URL` | `https://mon-site.netlify.app` | CORS + liens email |
| `SMTP_HOST/PORT/USERNAME/PASSWORD` | (relais réel) | emails de vérif/MFA |
| `SMTP_FROM_EMAIL` | `no-reply@mondomaine.com` | |
| `PLATFORM_ADMIN_EMAIL` | `admin@mondomaine.com` | compte admin initial |

> SMTP gratuit : Brevo (300 mails/j), Resend (3 000/mois), ou Gmail App Password.

**DNS** : créer un enregistrement `A` `api.mondomaine.com` → IP publique de la VM,
et ouvrir les ports **80** et **443** (firewall VM + security list cloud).

Premier boot manuel (vérifie que tout monte avant d'automatiser) :

```bash
docker compose -f deploy/compose/docker-compose.prod.yml --env-file .env up -d --build
# migrations + seed
COMPOSE="docker compose -f deploy/compose/docker-compose.prod.yml --env-file .env"
for s in auth-service iam-service osint-orchestrator; do $COMPOSE exec -T $s alembic upgrade head; done
$COMPOSE exec -T auth-service python -m auth_service.scripts.bootstrap_jwt_key
$COMPOSE exec -T iam-service python -m iam_service.scripts.seed_permissions
$COMPOSE exec -T iam-service python -m iam_service.scripts.seed_roles
curl https://api.mondomaine.com/health     # → 200
```

---

## 2. Préparer Netlify (one-time)

1. Créer un site vide sur Netlify (drag & drop n'importe quel dossier, ou
   "Add new site" > "Deploy manually").
2. Récupérer le **Site ID** : Site settings > General > *Site ID (API ID)*.
3. Créer un **token perso** : User settings > Applications > *New access token*.

---

## 3. Configurer GitHub (one-time)

`Settings > Secrets and variables > Actions` :

**Secrets**
| Nom | Valeur |
|---|---|
| `NETLIFY_AUTH_TOKEN` | token perso Netlify |
| `NETLIFY_SITE_ID` | API ID du site |
| `VPS_HOST` | IP/hostname de la VM |
| `VPS_USER` | utilisateur SSH (ex: `ubuntu`) |
| `VPS_SSH_KEY` | clé privée SSH (OpenSSH) autorisée sur la VM |

**Variables**
| Nom | Valeur |
|---|---|
| `BACKEND_API_URL` | `https://api.mondomaine.com` |

**Garde-fou humain** : `Settings > Environments > New environment > production`,
puis *Required reviewers* = toi. Chaque déploiement attendra ton approbation.

---

## 4. Flux automatique

À chaque merge sur `main`, [`.github/workflows/deploy.yml`](../.github/workflows/deploy.yml) :

1. **deploy-frontend** : build le SPA → déploie sur Netlify (injecte `BACKEND_API_URL` dans le proxy `/api/*`).
2. **deploy-backend** : SSH sur la VM → `git reset --hard origin/main` → `compose up -d --build` → migrations + seed.
3. **smoke-test** : `GET https://api.mondomaine.com/health` doit répondre 200.

Les jobs 1 et 2 sont bloqués sur l'environment `production` → ils attendent ton clic.

---

## 5. Rollback

Sur la VM :

```bash
cd ~/osint-platform
git reset --hard <sha-ou-tag-précédent>
docker compose -f deploy/compose/docker-compose.prod.yml --env-file .env up -d --build
```

Pour le frontend : Netlify garde tous les déploiements → onglet *Deploys* >
*Publish deploy* sur la version précédente (rollback en 1 clic).

---

## Notes

- **Observabilité** : non exposée publiquement. Pour l'activer :
  `docker compose ... --profile observability up -d`, puis tunnel SSH
  (`ssh -L 3001:localhost:3001 ...`).
- **Sauvegardes DB** : planifier `deploy/backup/backup.sh` via cron sur la VM.
- **osint-orchestrator** n'est pas dans la matrice `docker-build.yml` (GHCR) ;
  en prod il est **buildé sur la VM** par compose, donc OK. Si tu passes aux
  images GHCR pré-buildées, ajoute-le à la matrice.
