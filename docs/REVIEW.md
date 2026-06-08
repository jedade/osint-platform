# Senior review — pistes d'amélioration

Lecture transversale du codebase à l'état actuel (juste avant l'intégration
du premier moteur OSINT). Le but est de pointer les **patterns** qui vont
poser problème à l'échelle, les **gaps defense-in-depth** qui ne sont pas
des bugs mais des dettes, et les **leviers de productivité** qui paieront
sur la durée.

Ordre par sévérité **opérationnelle** : ce qui peut blesser en prod d'abord,
ce qui ralentit l'équipe ensuite, le confort en dernier.

Chaque section : ***Symptôme · Risque · Suggestion · Effort***.

---

## 🔴 Blocker — à traiter avant production

### B1. Refresh tokens en JSON body, pas en cookie HttpOnly
**Symptôme.** `LoginSuccessResponse.refresh_token` est retourné en JSON et le
SPA le stocke dans Zustand (en mémoire — pas localStorage, c'est déjà ça).

**Risque.** Un XSS qui injecte du code dans la SPA peut lire le store
Zustand et exfiltrer le refresh token (validité 30 jours). Les access tokens
courts (15 min) limitent l'impact mais le refresh est la cible juteuse.

**Suggestion.** Migrer le refresh vers un cookie `Set-Cookie: refresh=…;
HttpOnly; Secure; SameSite=Lax; Path=/api/v1/auth/refresh`. Côté auth-service,
lire le cookie dans le handler `/refresh` et ne plus le retourner en JSON.
Côté SPA, retirer la branche fallback dans `useAuthStore` et compter sur
`credentials: "include"` (déjà actif). L'`INTEGRATION.md` mentionne ce
chantier — il faut le concrétiser avant la mise en prod.

**Effort.** ~4h backend, ~1h frontend.

### B2. Trust headers : pas de validation de proxy de confiance
**Symptôme.** `client_ip()` dans iam-service et auth-service lit directement
`X-Forwarded-For` sans vérifier d'où vient le hop précédent.

**Risque.** Si jamais un service backend devient accessible hors gateway
(mauvaise config réseau, debug en prod, K8s NodePort, etc.), un client peut
forger XFF et passer pour n'importe quelle IP. Les rate-limits par IP, les
décisions de lockout et les entrées d'audit reposent là-dessus.

**Suggestion.** Configurer Uvicorn avec `--forwarded-allow-ips` strictement
limité aux IPs internes du réseau Docker `app`. Ou mieux : faire en sorte
que le gateway *signe* l'IP (par exemple via le HMAC inter-service déjà
existant) et que le backend ignore XFF inbound.

**Effort.** ~3h.

### B3. Pas de `docker-compose.prod.yml` réellement runnable
**Symptôme.** Le fichier de prod est documenté dans `INTEGRATION.md` mais
n'existe pas dans `deploy/compose/`. `verify-end-to-end` ne le couvre pas.

**Risque.** Le jour J de la mise en prod, on improvise — le hardening
(readonly rootfs, secrets externes, resource limits, restart policies) est
absent. Probabilité non nulle d'oublier un détail critique.

**Suggestion.** Créer `deploy/compose/docker-compose.prod.yml` qui :
- monte les secrets via Docker secrets (jamais via env vars `--inspect`)
- active `read_only: true` + tmpfs ciblé
- définit `cpus:` / `memory:` par service
- utilise des images pinned par tag immutable (pas `:latest`)
- Caddy avec Let's Encrypt production (drop `local_certs`)
- `restart: unless-stopped` partout
- 0 port exposé hors Caddy

Doubler avec un `scripts/verify_prod_compose.sh` qui boote ça contre un
domaine staging et joue le scénario complet.

**Effort.** ~1 jour.

### B4. Pas de purge des tables append-only (`login_attempts`, `outbox_events`)
**Symptôme.** `login_attempts` grossit indéfiniment ; `outbox_events.published_at`
n'est jamais nettoyé non plus.

**Risque.** En 6 mois sur une plateforme active, `login_attempts` peut
atteindre des millions de lignes. Les index s'alourdissent, les requêtes
rate-limit deviennent lentes.

**Suggestion.** Worker périodique (calqué sur `DeletionWorker`) qui purge
`login_attempts.attempted_at < now - 90d` et `outbox_events.published_at <
now - 30d` AND `published_at IS NOT NULL`. Garder l'audit_logs intacte
(legitimate interest RGPD Art. 6.1.f).

**Effort.** ~3h.

### B5. CORS allowlist en prod : pas de validation au boot
**Symptôme.** Pydantic Settings valide `http://` interdit en prod, mais
n'impose pas que `https://app.domain.com` soit présent — démarrage possible
avec `CORS_ALLOWED_ORIGINS=[]` (effectivement aucun frontend ne peut
parler).

**Risque.** Mauvaise mise en prod silencieuse : le SPA reçoit du `403` sur
préflight et personne ne sait pourquoi.

**Suggestion.** Ajouter un `model_validator` qui exige ≥1 origine en prod
ET refuse `*` partout.

**Effort.** ~30 min.

---

## 🟠 Élevé — à régler dans le mois

### H1. Une fuite d'audit-log column name
**Symptôme.** `AuditLog.metadata_` (suffixe underscore pour éviter le clash
avec `MetaData` de SQLAlchemy) → le DTO doit faire `alias='metadata_'` pour
le re-mapper sur `metadata` dans le JSON.

**Risque.** Faible code smell, mais ça va piquer quand on ajoutera un SDK
généré depuis OpenAPI : la field name côté client devient `metadata_`.

**Suggestion.** Renommer la **colonne SQL** en `event_metadata` (migration
+ accès via `Mapped[dict] = mapped_column("event_metadata", JSONB(), ...)`).
Garder le nom Python `metadata` côté ORM.

**Effort.** ~1h + 1 migration.

### H2. HMAC inter-service : secret unique partagé
**Symptôme.** `INTER_SERVICE_HMAC_SECRET` est un seul secret partagé par les
4 services. Compromission d'un = compromission de tous les liens internes.

**Risque.** Modéré aujourd'hui (les services sont sur le réseau Docker
`app`, isolé), mais ça remontera de niveau dès qu'on splittra sur plusieurs
hosts ou qu'un service deviendra accessible à un tiers (ex. iam-service
exposé pour un futur portail admin externe).

**Suggestion.** Pattern "key per service pair" : `HMAC_SECRET_AUTH_TO_IAM`,
`HMAC_SECRET_GATEWAY_TO_AUTH`, etc. Plus de bouts à rotater individuellement
en cas de compromission ciblée.

**Effort.** ~4h. Faire d'abord la rotation périodique (B6) — plus simple à
livrer ensemble.

### H3. Outbox publisher + event consumer in-process
**Symptôme.** Les boucles `OutboxPublisherWorker` et `EventConsumer` vivent
dans le lifespan FastAPI du service. Si le service est down, la publication
des events s'arrête (mais les rows restent dans `outbox_events` — la
delivery est éventuelle, c'est OK).

**Risque.** Faible — c'est `at-least-once` *par construction*. Mais lors
d'un redémarrage rolling, on aura un trou de quelques secondes où aucun
publisher ne tourne. Acceptable mais à documenter.

**Suggestion.** Court terme : rien. Long terme : extraire ces workers dans
un service ARQ dédié (`worker-service`) découplé du cycle de vie HTTP.

**Effort.** ~1 jour quand le moment vient.

### H4. RGPD Art. 15 / 20 : pas d'endpoint d'export
**Symptôme.** Le `GET /users/me` donne le profil mais pas les memberships,
ni les audit entries où l'utilisateur figure, ni ses sessions actives.

**Risque.** Risque légal modéré : un utilisateur peut techniquement
demander son export, mais la plateforme oblige à lui répondre manuellement
(via support). Inacceptable à l'échelle.

**Suggestion.** `GET /api/v1/users/me/export` qui retourne un `.zip` ou un
JSON structuré avec : profil, memberships actives, invitations envoyées,
sessions actives, audit entries où `actor_user_id == self`. Rate limit
strict (1/jour/user) pour éviter l'abus.

**Effort.** ~1 jour.

### H5. Permissions stales pendant ~15 min après un changement de rôle
**Symptôme.** Le JWT contient les permissions au moment de l'émission.
Après un changement de rôle, l'utilisateur garde ses anciennes permissions
jusqu'à expiration de l'access token (15 min max).

**Risque.** Cas concret : on rétrograde quelqu'un de Admin à Membre, mais
il/elle peut continuer à inviter pendant 15 min.

**Suggestion.** Trois options, par effort croissant :
1. Réduire `JWT_ACCESS_TTL_SECONDS` à 5 min — palliatif, coût élevé en
   refreshs.
2. Mettre `session_id` en blacklist Redis lors d'un changement de rôle
   pour forcer un refresh immédiat — déjà 90% du chemin via `JTIBlacklist`,
   il faut juste l'invoquer dans `MembershipService.assign_role`.
3. Le gateway pourrait appeler IAM sur chaque requête sensible (mais ça
   tue la latence).

L'option 2 est la bonne — gratos en effort, gagne 15 min de fenêtre.

**Effort.** ~2h.

### H6. Pas d'index sur les soft-deletes
**Symptôme.** Les requêtes implicites `WHERE deleted_at IS NULL` ne sont
pas appuyées par un index partiel. Sur `users` ça va passer un moment, sur
`organizations` aussi, mais quand on aura 100k orgs et que la majorité
seront `active`, le scan devient lourd.

**Suggestion.** Ajouter par migration :
```sql
CREATE INDEX ix_users_active ON users (id) WHERE deleted_at IS NULL;
CREATE INDEX ix_organizations_active ON organizations (id) WHERE deleted_at IS NULL;
```

**Effort.** ~30 min.

---

## 🟡 Moyen — pour la prochaine itération

### M1. Code dupliqué : email layer entre auth-service et iam-service
**Symptôme.** `auth_service/email/` et `iam_service/email/` partagent 80%
de leur code (sender Jinja+fastapi-mail, structure templates, SMTP config).
Les templates eux-mêmes diffèrent — c'est OK.

**Suggestion.** Extraire l'`EmailSenderBase` + le rendering Jinja vers
`libs/osint-common/email/`. Chaque service garde ses templates et la
config SMTP locale. Sentinelle : si on ajoute un 3e service avec besoin
d'email (cf. notification-service futur), refactor obligatoire.

**Effort.** ~3h.

### M2. `users.status` / `organizations.type` non typés au DB
**Symptôme.** Strings libres sans `CHECK` constraint ni Enum Postgres :
`status IN ('active', 'disabled', 'deleted')` n'est garanti que par le
code applicatif.

**Risque.** Un futur bug ou une intervention DB directe peut insérer un
status inattendu, et le code applicatif n'est pas exhaustif côté
pattern-matching.

**Suggestion.** Soit Postgres ENUM, soit `CHECK` constraint sur la colonne.
Préférence pour CHECK (plus facile à étendre par migration). Pareil pour
`organizations.type` et `policy_signed_via`.

**Effort.** ~1h par champ + migration.

### M3. Multi-tenancy : pas de Row-Level Security Postgres
**Symptôme.** L'isolation par `organization_id` est purement applicative
(repository layer). Tests BOLA en place, c'est solide. Mais zéro filet
côté DB.

**Risque.** Une seule requête SQL oubliée sans `WHERE organization_id = …`
peut fuiter des données cross-tenant. Le risque est faible avec la
discipline actuelle, mais pas zéro.

**Suggestion.** Sur les tables futures sensibles (`scans`, `findings`,
`reports`), activer Postgres RLS :
```sql
ALTER TABLE scans ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON scans
  USING (organization_id = current_setting('app.current_org_id')::uuid);
```
+ injecter `SET LOCAL app.current_org_id = …` au début de chaque requête
HTTP via un dependency.

Pour les tables actuelles : faisable mais touche tous les tests intégration.
À planifier en phase dédiée. **Defense in depth — pas un bug.**

**Effort.** ~2 jours pour le pattern + 1 jour par table existante.

### M4. Endpoints internes : HMAC oui, mais pas de mTLS
**Symptôme.** Le HMAC inter-service signe la requête, mais le canal HTTP
reste en clair (réseau Docker `app`).

**Risque.** Si un attaquant s'introduit sur le réseau `app` (ex. compromise
de container voisin), il/elle voit passer du contenu clair. HMAC empêche
seulement la falsification, pas l'écoute.

**Suggestion.** mTLS entre services via Caddy interne ou un sidecar (Linkerd
si on passe à K8s, sinon SPIFFE). Lourd à mettre en place ; pour l'instant
le réseau Docker `internal: true` est une mitigation raisonnable.

**Effort.** ~3 jours quand le besoin émerge.

### M5. Front : pas d'error boundary global
**Symptôme.** Une exception en cours de render dans n'importe quelle
feature crash le SPA tout entier (écran blanc).

**Suggestion.** Wrapper `<ErrorBoundary>` au niveau du `<App>` qui :
- log l'erreur (Sentry-compatible — pas encore intégré)
- affiche un fallback "quelque chose s'est mal passé · request_id: …"
- propose **Recharger** + **Retourner à la landing**

**Effort.** ~1h.

### M6. Front : pas de persistance auth après F5
**Symptôme.** Comme refresh_token est en mémoire (et pas en cookie
HttpOnly), un F5 reconnecte par défaut. C'est cohérent avec la politique
de sécurité actuelle mais frustrant pour l'utilisateur.

**Suggestion.** Une fois B1 fait (refresh en cookie HttpOnly), au boot du
SPA, faire un `POST /auth/refresh` automatique : si le cookie est là, on
récupère un access token et l'utilisateur reste connecté. Sinon, redirige
vers /login.

**Effort.** ~2h (après B1).

### M7. Dates frontend : pas de locale
**Symptôme.** `.toLocaleDateString()` sans argument → utilise la locale OS
du navigateur, pas la langue choisie dans le SPA.

**Suggestion.** Helper `formatDate(date, lang)` qui prend en compte
`useApp().lang`.

**Effort.** ~1h + greps.

### M8. Sélecteurs Playwright basés sur regex labels
**Symptôme.** `getByLabel(/email/i)` est fragile : si le wording FR/EN
change, les tests cassent.

**Suggestion.** Ajouter `data-testid="login-email"`, `data-testid="mfa-code-0"`
etc. sur les éléments critiques. Les tests deviennent indépendants du
contenu visuel.

**Effort.** ~2h pour les éléments des golden paths.

### M9. Audit log : pas de job de vérification d'intégrité
**Symptôme.** La chaîne de hash est calculée à l'insertion mais jamais
re-vérifiée. Une rupture passerait inaperçue.

**Suggestion.** `iam_service.scripts.verify_audit_chain` : itère sur les
entrées par org, recompute le `current_hash`, alerte si mismatch. Cronné
via ARQ ou en target Make pour les admins.

**Effort.** ~3h.

---

## 🟢 Faible — polish

### L1. `health` ne vérifie pas les dépendances
**Symptôme.** `/health` retourne `{status:"ok"}` tant que le process Python
répond. `/ready` vérifie DB+Redis mais est `include_in_schema=False`. Le
gateway lui ne vérifie ni auth-service ni iam-service.

**Suggestion.** Caddy + healthcheck Docker utilisent `/health` → le service
peut être "healthy" alors que la DB est down. Bug d'opérations. Soit
remplacer `/health` par un check léger (5 lignes), soit basculer les
healthchecks Docker sur `/ready`.

**Effort.** ~30 min.

### L2. Scalar / Swagger via CDN public
**Symptôme.** Les UIs de doc API chargent du JS depuis `cdn.jsdelivr.net`.
Pas de CSP correspondant côté gateway (CSP actuel = `script-src 'self'`).

**Risque.** Doit faire planter le chargement de Scalar sous CSP stricte —
soit le CSP s'autorise jsdelivr (mauvais), soit on self-host les bundles.

**Suggestion.** Self-host les WOFF/CSS/JS des UIs sous `frontend/public/`.
Lourd mais alignement parfait avec la politique zero-third-party.

**Effort.** ~2h.

### L3. `osint_common.errors.NotFoundError` : un seul code = NOT_FOUND
**Symptôme.** Les BOLA et les "vraiment pas trouvé" partagent le même code.
Du côté observabilité, impossible de distinguer "scan d'énumération" de
"l'utilisateur a un lien périmé".

**Suggestion.** Garder le **status HTTP 404** pour les deux (anti-BOLA),
mais ajouter un champ d'audit interne `not_found_reason` qui distingue.

**Effort.** ~1h.

### L4. Pas de CHANGELOG
**Symptôme.** Le repo n'a pas de `CHANGELOG.md`. Pour un produit qui se
vend en SaaS + self-host, c'est un manque.

**Suggestion.** Adopter [Keep a Changelog](https://keepachangelog.com/).
Une entrée par release, format strict. Plus tard, générer depuis les
conventional commits via `git-cliff`.

**Effort.** ~30 min initial + discipline.

### L5. CI : `verify-end-to-end` pas dans le pipeline
**Symptôme.** Le job `verify-e2e` existe mais conditionné à PR uniquement.
Sur main il ne tourne pas.

**Suggestion.** Le rendre obligatoire au merge (`needs: [test-unit,
test-integration, verify-e2e]`).

**Effort.** ~15 min.

### L6. README "What v1 does NOT include"
**Symptôme.** Le README liste tout ce qui marche, donc un lecteur peut
croire que tout est disponible. Pas de section "explicitement absent".

**Suggestion.** Ajouter "## What's not in v1 (yet)" listant : OAuth
providers, scanner-service, API keys UI, webhooks UI, billing, RGPD export.
Évite les déconvenues commerciales.

**Effort.** ~15 min.

### L7. Bruno collections : pas de pre-request token check
**Symptôme.** Si un test Bruno tourne avec un access token expiré, il
échoue avec 401 sans tenter le refresh.

**Suggestion.** Hook `pre-request` global qui vérifie `accessExpiresAt`
et refresh si nécessaire. Bruno supporte ça.

**Effort.** ~1h.

---

## 🧩 Architecture — pistes structurelles

Ces points ne sont pas des bugs : ce sont des **virages** à anticiper.

### A1. Identité du gateway dans l'audit
Actuellement, les audit entries notent l'action côté backend (iam-service
qui insère). Si demain on veut tracer "quelle requête HTTP a déclenché ça"
(pour corréler avec les access logs), il faut propager le **`X-Request-ID`**
du gateway dans le champ `metadata` d'audit. Déjà disponible côté gateway
(injecté par `RequestIDMiddleware`), il suffit que les backends le lisent
et l'ajoutent à chaque `audit.record(...)`.

### A2. Outbox events → versionnage
La table `outbox_events` stocke `payload: JSONB`. Aucun champ `schema_version`
n'est imposé au niveau DB. Quand un consumer décodera des events de v1 et
v2 mélangés, il faudra discriminer. Le `EventEnvelope` Pydantic a déjà un
`schema_version: int = 1` — bon réflexe, il faut juste **n'oublier de l'incrémenter
quand le payload change**, et que les consumers vérifient.

### A3. SPA et i18n — externalisation
`OSINTIA_I18N` est un literal TypeScript en dur. Pour ajouter une 3e langue
(es, pt, ar...), il faut éditer du code. À l'échelle, externaliser dans des
fichiers JSON (`locales/fr.json`) et utiliser `i18next` (ou similaire)
deviendra nécessaire.

### A4. Le frontend monolithique
`Landing.tsx` fait 980 lignes, un seul fichier. C'est tenable. Mais
`features/scan/`, `features/graph/`, `features/report/` vont grandir vite
quand les moteurs OSINT arriveront. Anticiper : code-splitting par feature
via React.lazy + chunks Vite séparés.

### A5. Microservices : ratio cohérence/découplage
3 services pour Phase 1 → 4 quand scanner arrive → 5 si on ajoute
notification-service → … La complexité opérationnelle grimpe linéairement.
Trois décisions à prendre tôt :

- **Quand consolider** : si auth-service et iam-service ne se déploient
  jamais indépendamment, ils peuvent fusionner. Quelques mois d'usage diront.
- **Quand séparer** : le scanner sera lourd (workers, queues, drivers).
  Il faut le sortir dès le départ ; pas le mettre dans iam-service.
- **Le worker service** : ne pas trop tarder. Dès qu'il y a 2+ workers
  in-process (déjà : outbox publisher + event consumer + deletion worker
  dans iam-service), c'est qu'il faut un service dédié.

---

## 📈 Pratiques d'équipe — pour la durabilité

### P1. Conventional commits + CHANGELOG auto
Sentinelle systémique. Sans ça, dans 6 mois on ne saura plus qui a touché
quoi. Déjà installé via pre-commit (`conventional-pre-commit`) — manque
juste de discipline et le CHANGELOG (L4).

### P2. ADRs (Architecture Decision Records)
Pas un seul ADR dans le repo. Toutes les décisions importantes
(Argon2id vs bcrypt, Caddy vs Nginx, Redis Streams vs Kafka, soft-delete
vs hard, etc.) sont implicites. Adopter un dossier `docs/adr/` avec un
template léger (Michael Nygard) — quand un nouveau dev arrive, il/elle
comprend les "pourquoi" en 30 min au lieu de 3 mois.

### P3. Tests de mutation
Mentionné dans `docs/TESTING.md` mais jamais configuré. `mutmut` ou
`cosmic-ray` sur `libs/osint-common` (le code le plus partagé, donc le plus
critique) révélerait les tests qui passent par chance.

### P4. SBOM dans la pipeline release
La pipeline `docker-build.yml` génère un SBOM par image, c'est bien. Il
manque l'**archivage** (signed-and-stored quelque part — GHA artifacts ou
un attestation registry). Sans archivage, en cas de CVE on ne peut pas
prouver "l'image v1.2.3 contenait libfoo 4.5.6".

### P5. Threat modeling continu
`THREAT_MODEL.md` a été fait une fois. Chaque ajout de feature majeure
(scanner OSINT, API keys, webhooks) devrait déclencher une revue STRIDE
dédiée. Procédure légère : section dédiée dans le template de PR pour les
PR taguées `security` ou `feat`.

---

## 📋 Action items résumés

Si tu ne dois faire que quelques actions avant le premier moteur OSINT,
voici mes 5 priorités :

1. **B1** — refresh token en cookie HttpOnly (~5h, gros gain sécurité)
2. **B4** — purge `login_attempts` + `outbox_events` (~3h, évite la dette)
3. **H5** — invalidation RBAC immédiate à un changement de rôle (~2h)
4. **L1** — healthcheck qui vérifie vraiment les deps (~30min)
5. **L6** — README "what's NOT in v1" (~15min, gain commercial)

Tout le reste peut attendre la première vague de feedback utilisateurs.

---

## 🎯 Décision finale

L'état actuel **est** test-ready pour un soft-launch / beta privée. Les 5
items ci-dessus devraient être faits avant un launch public payant. Le
reste s'amortit sur 6 mois.

Bonne nouvelle : **rien dans cette liste n'est un design flaw fondamental**.
Tous les patterns sont sains, l'ergonomie sécurité est bonne, et le
découpage en services est défendable. Ce qui reste, c'est de la dette
typique d'un projet jeune — à payer continuellement, pas par grands
sprints.
