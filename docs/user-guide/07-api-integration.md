# 7 — Intégration API

L'API REST OSINTIA est un produit de première classe : toute action faite
depuis la SPA est aussi disponible programmatiquement. C'est ce qui permet
de brancher OSINTIA à :

- Votre **SOAR** (Splunk SOAR, IBM SOAR, XSOAR)
- Votre **SIEM** (Splunk, Elastic, Datadog, Sentinel)
- Votre **ticketing** (Jira, ServiceNow, Linear)
- Votre **chat** (Slack, Teams, Mattermost) via webhook
- Vos pipelines **ETL / data lake**
- Votre **portail interne**

## 7.1 — Documentation interactive

Trois UI alimentées par la même spec OpenAPI 3.1 :

| URL | Pour quoi |
|---|---|
| <https://localhost/api/scalar> | **UI moderne recommandée** — explorer + try-it |
| <https://localhost/api/docs> | Swagger UI classique, persistence des tokens |
| <https://localhost/api/redoc> | Lecture seule, design éditorial |
| <https://localhost/api/openapi.json> | Spec brute — pour générer un SDK ou importer dans Postman/Bruno |

Pour tester avec votre token : collez-le dans le bouton **Authorize** en
haut à droite de Swagger/Scalar.

## 7.2 — Authentification

L'API utilise des **JWT RS256** signés par OSINTIA. Trois façons d'obtenir
un token :

### Option 1 — Login interactif (mêmes endpoints que la SPA)

```http
POST /api/v1/auth/login
Content-Type: application/json

{ "email": "you@example.com", "password": "…" }
```

Si MFA activée : 202 avec `mfa_token`, puis :
```http
POST /api/v1/auth/mfa/verify
{ "mfa_token": "…", "code": "123456" }
```

Réponse :
```json
{
  "access_token": "eyJhbGciOi…",
  "refresh_token": "Yk0xLR…",
  "token_type": "Bearer",
  "access_expires_in": 900,
  "refresh_expires_in": 2592000,
  "aal": "AAL2"
}
```

### Option 2 — Clés API (en préparation)

Pour les intégrations machine-to-machine sans utilisateur humain. UI dans
**Paramètres → Clés API** (bientôt). Chaque clé sera scopée à un ensemble
de permissions limité.

### Utilisation du token

Toute requête authentifiée :
```http
GET /api/v1/users/me
Authorization: Bearer <access_token>
```

## 7.3 — Validation côté votre infrastructure

Le JWKS public est disponible sur :
```
GET https://localhost/.well-known/jwks.json
```

Vous pouvez valider les JWT OSINTIA depuis votre backend sans appeler
OSINTIA. Exemple en Python :

```python
import jwt
from jwt import PyJWKClient

JWKS_URL = "https://localhost/.well-known/jwks.json"
jwks = PyJWKClient(JWKS_URL)

def verify(token: str) -> dict:
    signing_key = jwks.get_signing_key_from_jwt(token).key
    return jwt.decode(
        token,
        signing_key,
        algorithms=["RS256"],
        audience="osint-platform-api",
        issuer="https://localhost",
    )
```

Mettez en cache le JWKS 1 heure. Les clés tournent tous les 90 jours,
l'ancienne reste valide 30 jours de grâce.

## 7.4 — Rotation des tokens (refresh)

Le token d'accès expire en 15 minutes. Pour le rafraîchir :

```http
POST /api/v1/auth/refresh
{ "refresh_token": "…" }
```

**Famille de rotation** : à chaque refresh, l'ancien token est révoqué et
un nouveau est émis dans la même famille. Si vous présentez un refresh
déjà rotaté (replay), **toute la famille est révoquée** et l'utilisateur
doit se reconnecter. Conséquence pratique : si votre intégration garde des
copies de refresh tokens, assurez-vous d'utiliser la dernière reçue.

## 7.5 — Rate limits

Les limites sont par défaut :
- **Endpoints non authentifiés** : 60 / min / IP
- **Endpoints authentifiés** : 1000 / heure / utilisateur
- **Endpoints admin** : 5000 / heure / utilisateur
- **Login** : 5 / min / IP, 10 / heure / email
- **Refresh** : 60 / min / utilisateur
- **MFA verify** : 5 / 10 min / utilisateur

Au dépassement, HTTP **429** avec header `Retry-After: <secondes>`.

Implémentez du **backoff exponentiel** avec jitter dans votre client.

## 7.6 — Format d'erreur uniforme

Toutes les erreurs OSINTIA respectent ce schéma :

```json
{
  "error": {
    "code": "INVALID_CREDENTIALS",
    "message": "Invalid email or password",
    "details": {},
    "request_id": "550e8400-e29b-41d4-a716-446655440000",
    "timestamp": "2026-05-26T12:34:56.789Z",
    "docs_url": "https://docs.osint-platform.com/errors/INVALID_CREDENTIALS"
  }
}
```

Le `request_id` est aussi renvoyé dans le header `X-Request-ID` — incluez-le
dans vos tickets de support.

Codes les plus courants : `VALIDATION_ERROR`, `INVALID_CREDENTIALS`,
`PERMISSION_DENIED`, `NOT_FOUND`, `CONFLICT`, `RATE_LIMITED`,
`REAUTH_REQUIRED`, `INSUFFICIENT_AAL`, `BUSINESS_RULE_VIOLATED`.

## 7.7 — Pagination

Toutes les listes :
- `?limit=N` (défaut 20, max 100)
- `?offset=N` (défaut 0, max 10 000)

Réponse :
```json
{
  "items": [ … ],
  "total": 187,
  "limit": 20,
  "offset": 40
}
```

## 7.8 — Idempotency-Key (en préparation)

Pour les mutations critiques, envoyez un header `Idempotency-Key: <UUID v4>`.
La réponse de la première requête sera cachée 24h ; toute requête identique
avec la même clé renverra le résultat cached. Évite les doublons en cas de
retry réseau.

## 7.9 — Webhooks (en préparation)

OSINTIA enverra à vos URLs configurées les événements suivants :
- `auth.login_succeeded` (avec IP suspecte)
- `organization.policy_signed`
- `invitation.accepted`
- `scan.completed` (Phase moteurs OSINT)
- `finding.created` (Phase moteurs OSINT)

Les payloads seront signés HMAC-SHA-256 avec un secret partagé.
Configuration UI dans **Paramètres → Webhooks**.

## 7.10 — Bruno collection

Une collection [Bruno](https://www.usebruno.com/) testable est fournie dans
le repo : `api-contracts/bruno/osint-platform/`. Importez-la, choisissez
l'environnement `local` ou `production`, et lancez les requêtes — les tokens
sont auto-stockés et propagés entre les appels.

## 7.11 — Génération de SDK

Depuis la spec OpenAPI à `/api/openapi.json`, générez un SDK dans le langage
de votre choix :

```bash
# Python
openapi-python-client generate --url https://localhost/api/openapi.json

# TypeScript
npx openapi-typescript https://localhost/api/openapi.json -o osintia.ts

# Go
oapi-codegen -package osintia https://localhost/api/openapi.json > sdk.go
```

## 7.12 — Sécurité de vos intégrations

- **Stockez les refresh tokens** dans un secret manager (Vault, AWS Secrets
  Manager, Doppler). Jamais en clair dans le code.
- **Stockez les access tokens** uniquement en mémoire — leur durée de vie
  courte (15 min) limite l'impact d'une fuite.
- **Vérifiez les certificats TLS** côté votre client (`verify=True` en
  Python). En dev, le cert Caddy local est self-signed — n'acceptez
  `verify=False` que sur localhost.
- **Auditez vos appels** : OSINTIA journalise chaque action côté serveur,
  mais vous devriez aussi tracer vos requêtes sortantes.
- **Permission minimale** : créez des comptes de service avec uniquement
  les permissions strictement nécessaires.

## 7.13 — Status & versioning

- L'API est versionnée par URL : tous les paths commencent par `/api/v1/`.
- Les endpoints dépréciés émettent un header `Sunset: <RFC 1123 date>` au
  moins 6 mois avant retrait.
- Le statut opérationnel est publié sur `https://localhost/health` (200 OK
  = tout va bien).
