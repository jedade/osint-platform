# 6 — Conformité & audit

OSINTIA est conçue pour respecter **par défaut** :
- **RGPD** (Règlement UE 2016/679)
- **eIDAS** (Règlement UE 910/2014) — signature électronique
- **Loi 2017-20 portant Code du numérique de la République du Bénin** —
  Livre III (signature) + Livre V (données personnelles)
- **OWASP API Security Top 10 (2023)**
- **NIST SP 800-63B-4** — assurance d'authentification AAL2

La matrice de conformité détaillée est dans
[docs/COMPLIANCE.md](../COMPLIANCE.md) et
[docs/COMPLIANCE_BENIN.md](../COMPLIANCE_BENIN.md).

## 6.1 — Journal d'audit (audit log)

Chaque action sensible produit une entrée d'audit immutable :

| Action | Sévérité |
|---|---|
| `user.registered` | info |
| `user.email_verified` | info |
| `auth.login_succeeded` / `auth.mfa_succeeded` | info |
| `auth.login_failed` | warning |
| `auth.session_terminated` | info |
| `organization.created` / `updated` | info |
| `organization.deleted` | warning |
| **`organization.policy_signed`** | **critical** |
| `role.assigned` | info |
| `membership.granted` / `revoked` | info / warning |
| `invitation.sent` / `accepted` / `revoked` | info |
| **`user.deletion_requested`** | **critical** |
| **`user.purged`** | **critical** |

### Intégrité du journal

Le journal est protégé à **trois niveaux** :

1. **Postgres RULES** bloquent silencieusement les `UPDATE` et `DELETE` sur
   la table `audit_logs`. Toute tentative est ignorée — la donnée reste
   intacte.
2. **Chaîne de hash SHA-256** : chaque entrée contient le `current_hash` =
   SHA-256(entrée + previous_hash). Modifier une entrée invalide toute la
   suite de la chaîne.
3. **Job d'intégrité quotidien** (en préparation) qui vérifie la chaîne et
   alerte sur toute brèche.

### Consultation

Page **Paramètres → Audit logs**. 50 entrées par page, pagination simple.
Permission requise : `audit:read` (Owner, Admin, Auditeur).

Endpoint : `GET /api/v1/orgs/{id}/audit?limit=50&offset=0`.

### Export

L'export complet en JSON est en préparation (pour archivage légal, audit
externe, etc.). Pour le moment, copier depuis l'UI ou utiliser l'endpoint
API directement.

## 6.2 — Charte de sécurité (consentement éclairé)

Voir le module 2.2 pour le processus de signature.

Le statut courant est visible dans **Paramètres → Conformité** :
- État : signée / non signée / nouvelle version disponible
- Version exacte signée (ex. `2026-05-26.v1`)
- Langue
- Méthode (code OTP ou signature en ligne)
- Horodatage

Endpoint : `GET /api/v1/orgs/{id}/policy/status`.

## 6.3 — Vos droits RGPD

### Art. 15 — Droit d'accès

`GET /api/v1/users/me` retourne **toutes** les données personnelles vous
concernant que la plateforme stocke côté IAM (profil + appartenance org +
rôle + permissions). Une fonction d'export RGPD complet (audit entries vous
concernant, sessions, etc.) en archive `.zip` est en préparation.

### Art. 16 — Droit de rectification

`PATCH /api/v1/users/me` ou via **Mon compte → Profil**. Toute modification
est journalisée en `user.profile_updated`.

### Art. 17 — Droit à l'effacement

**Action sensible** — nécessite AAL2 + ré-auth ≤ 12h.

Endpoint : `DELETE /api/v1/users/me`. Depuis l'UI : **Paramètres →
Conformité → Droit à l'effacement**.

Conséquences immédiates :
- Statut passé à `deleted` (soft delete)
- Toutes vos sessions et refresh tokens sont révoqués
- Vous êtes déconnecté·e de tous les appareils
- Un email de confirmation est envoyé avec la **date de purge** (30 jours
  plus tard)

Conséquences après 30 jours :
- Le compte est **hard-deleted** (purgé définitivement) par un worker
  périodique
- Vos memberships et challenges MFA sont supprimés en cascade
- Les entrées d'audit où vous étiez `actor_user_id` voient ce champ passer à
  `NULL` — l'audit reste mais ne pointe plus sur votre identité
- Un email de confirmation final n'est **pas** envoyé (votre email est
  également effacé)

**Restauration possible avant les 30 jours** : connectez-vous, vous serez
guidé·e vers une option "annuler la suppression" (en préparation).

Base légale : RGPD Art. 17 + Code du numérique du Bénin Art. 391+.

### Art. 20 — Droit à la portabilité

L'export structuré (JSON) de vos données est en préparation. Pour le moment,
appelez `GET /api/v1/users/me` et `GET /api/v1/orgs/{id}/audit` avec un
client Bruno ou curl pour récupérer ce que vous avez besoin.

## 6.4 — Spécificités Bénin (PSSIE & Code du numérique)

OSINTIA peut être hébergée sur le territoire béninois pour satisfaire les
exigences de localisation des données. Le champ
`organizations.data_region` documente votre région de stockage.

Pour les clients du secteur public béninois, la PSSIE (Politique de
Sécurité des SI de l'État) sert de cadre de référence ; voir
[docs/COMPLIANCE_BENIN.md](../COMPLIANCE_BENIN.md) pour la cartographie
contrôle-par-contrôle.

## 6.5 — Notification d'incident

En cas d'incident de sécurité affectant vos données :
- Vous êtes informé·e par email (champ `users.email`) dans les 72h (RGPD
  Art. 33-34)
- La CCNI Bénin est notifiée si vous êtes résident·e béninois (Code du
  numérique Art. 424)
- La CNIL UE est notifiée si vous êtes résident·e UE
- Un communiqué public est publié sur le statut OSINTIA

Pour signaler un incident vous-même :
`security@osint-platform.com` (PGP key sur demande).
