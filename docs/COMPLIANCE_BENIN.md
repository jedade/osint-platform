# Conformité — République du Bénin

OSINTIA opère sous deux familles de règlements : européennes (RGPD, eIDAS) et
béninoises (Loi 2017-20 portant Code du numérique, PSSIE). Cette matrice
montre comment notre architecture répond à chaque exigence.

## Vue d'ensemble

| Référentiel | Couverture |
|---|---|
| **RGPD (UE 2016/679)** | Art. 5/6/7/15/16/17/30/32/33/34 |
| **eIDAS (UE 910/2014)** | Signature électronique simple via OTP |
| **Loi 2017-20 — Code du numérique du Bénin** | Livre V (données personnelles) + Livre III (signature) |
| **PSSIE — Politique de Sécurité des SI de l'État** | Contrôles techniques alignés ISO 27001 / ANSSI |

---

## Code du numérique — Loi 2017-20 du 20 avril 2018

### Livre III — Confiance électronique

| Article | Exigence | Implémentation |
|---|---|---|
| **Art. 269-271** | Signature électronique simple | OTP par email (6 digits, bcrypt, TTL 10 min) — `policy_signing_challenges` |
| **Art. 272+** | Cachet électronique / horodatage | Audit log immutable horodaté UTC + hash chain SHA-256 |
| **Art. 297** | Conservation des preuves électroniques | `audit_logs` append-only via RULES PostgreSQL ; intégrité vérifiable jusqu'à la première entrée |
| **Art. 301** | Identification du signataire | `policy_signed_by_user_id` + email + IP + UA capturés ; horodatage immuable |

### Livre V — Protection des données personnelles

| Article | Exigence | Implémentation |
|---|---|---|
| **Art. 385** | Licéité du traitement | Consentement (charte signée) + intérêt légitime documenté |
| **Art. 386** | Finalité déterminée | Définie dans la charte de sécurité affichée avant signature |
| **Art. 388-389** | Minimisation + exactitude | DTOs typés stricts ; champs uniquement nécessaires ; `PATCH /users/me` permet la rectification |
| **Art. 390** | Durée de conservation | 30 jours grâce après deletion (`DELETION_GRACE_DAYS`) puis purge ; audit conservé sous base légale Art. 6.1.f RGPD |
| **Art. 391-395** | Droits du titulaire | Accès (`GET /users/me`), rectification (`PATCH /users/me`), effacement (`DELETE /users/me`), portabilité (export Phase 7) |
| **Art. 396** | Information préalable | Charte de sécurité affichée intégralement, lecture jusqu'au bout requise avant signature |
| **Art. 419-422** | Sécurité du traitement | Argon2id, JWT RS256, TLS 1.2+, audit, segmentation réseau, secrets gérés |
| **Art. 424** | Notification de violation | Runbook `docs/INCIDENT_RESPONSE.md` — notification CCNI dans les 72h en cas de fuite |

### Livre VI — Cybersécurité (sélections applicables aux opérateurs)

| Article | Exigence | Implémentation |
|---|---|---|
| Confidentialité, intégrité, disponibilité | TLS, audit hash-chain, healthchecks + restart unless-stopped, backups | ✅ |
| Traçabilité des accès | `login_attempts` + `active_sessions` + `audit_logs` avec IP/UA | ✅ |
| Gestion des incidents | SLA SEV1-4 + post-mortem documenté | ✅ |

---

## PSSIE — Politique de Sécurité des Systèmes d'Information de l'État

La PSSIE n'est applicable de plein droit qu'aux administrations publiques
béninoises, mais nous l'utilisons comme cadre de référence pour la maturité
sécurité — particulièrement pour les clients secteur public.

| Domaine PSSIE | Contrôle |
|---|---|
| Gouvernance | `docs/SECURITY.md` (10 principes), `docs/THREAT_MODEL.md` (STRIDE par service) |
| Identification/authentification | NIST AAL2 (mot de passe Argon2id + MFA email OOB), JWT RS256 rotation 90j |
| Contrôle d'accès | RBAC avec 23 permissions + 5 rôles système, BOLA-safe (404 not 403), BOPLA via DTOs whitelist |
| Cryptographie | Argon2id, RS256, AES-GCM, HKDF, HMAC-SHA-256 — toutes via `cryptography` et `passlib` |
| Journalisation | structlog JSON + PII scrubber + audit immutable hash-chain |
| Continuité d'activité | Backups Postgres (`deploy/backup/`), restart policies, healthchecks |
| Gestion des incidents | `docs/INCIDENT_RESPONSE.md` — runbook + matrice de sévérité |
| Sensibilisation | Charte de sécurité obligatoire pour chaque organisation cliente |

---

## RGPD — UE 2016/679 (référence)

Le RGPD reste applicable directement pour tout traitement de données de
résidents UE. La conformité Bénin n'exempte pas du RGPD ; les deux se
superposent.

| Article RGPD | Implémentation |
|---|---|
| Art. 5 (principes) | DTOs limités, finalité affichée, exactitude via auto-update profil |
| Art. 6 (licéité) | Consentement explicite (signature charte) + intérêt légitime (audit) |
| Art. 7 (consentement) | Bouton "Accepter" actif **uniquement** après scroll jusqu'au bout de la charte + saisie nom org **ou** OTP par email |
| Art. 12-14 (transparence) | Charte de sécurité lisible en FR/EN avant signature |
| Art. 15 (accès) | `GET /api/v1/users/me` (vue self complète) |
| Art. 16 (rectification) | `PATCH /api/v1/users/me` (champs whitelistés) |
| Art. 17 (effacement) | `DELETE /api/v1/users/me` avec grâce 30j puis purge cascade |
| Art. 25 (privacy by design) | Multi-tenant strict, JWT court (15 min), refresh family rotation |
| Art. 30 (registre des traitements) | Audit log immutable = registre techniquement vérifiable |
| Art. 32 (sécurité) | Voir tableau Art. 419-422 du Code du numérique |
| Art. 33-34 (notification) | Runbook `docs/INCIDENT_RESPONSE.md` (≤72h) |

---

## Données personnelles collectées

| Donnée | Catégorie | Base légale | Conservation |
|---|---|---|---|
| Email | Identifiant | Consentement (Art. 7 RGPD) | Durée du compte + 30j grâce + audit (anonymisé) |
| Nom complet | Identifiant | Consentement | Idem |
| Mot de passe (Argon2id) | Authentification | Exécution contractuelle (Art. 6.1.b) | Durée du compte ; jamais en clair |
| Téléphone | Optionnel | Consentement | Durée du compte |
| Locale + timezone | Préférence | Intérêt légitime (UX) | Durée du compte |
| IP + User-Agent dans audit | Sécurité | Intérêt légitime (Art. 6.1.f) | Audit immutable — légalement justifié |
| OAuth tokens | Authentification fédérée | Consentement | Durée de validité du provider |

---

## Transferts hors UE

OSINTIA est hébergeable :
- **En UE** (recommandé pour clients UE/Bénin) — pas de transfert hors UE.
- **Self-hosted en RDC, Bénin, etc.** — données restent dans le pays.
- **Cloud US** — sous condition de clauses contractuelles types (UE) + ABRA Bénin.

Le champ `organizations.data_region` documente la région choisie par l'org.

---

## Disclosure & contact

- DPO : `dpo@osint-platform.com`
- Sécurité : `security@osint-platform.com`
- CCNI Bénin (Commission Nationale de l'Informatique et des Libertés —
  équivalent CNIL) : à contacter en cas d'incident affectant des résidents
  béninois (Art. 424 Code du numérique).
- CNIL UE (autorité chef de file UE) : pour les violations affectant des
  résidents UE.

---

## Auditabilité

Chaque signature de la charte est journalisée avec :
- ID utilisateur signataire
- Email
- IP + User-Agent
- Version exacte de la charte signée
- Locale (FR/EN)
- Méthode (`code` OTP ou `signature` inline)
- Horodatage UTC
- Hash chain SHA-256 vers l'entrée précédente

Le journal est exportable et **techniquement immutable** (Postgres RULES
bloquent UPDATE/DELETE silencieusement ; toute tentative de modification
nécessiterait de droper la règle, ce qui apparaîtrait dans le WAL).
