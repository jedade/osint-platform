# 4 — Compte & paramètres

## 4.1 — Profil utilisateur

Accédez à votre profil via le menu utilisateur (en haut à droite) →
**Mon compte**.

Champs modifiables :
- **Nom complet**
- **Avatar URL** — pour l'instant une URL externe vers une image
- **Téléphone** — optionnel
- **Locale** — `fr` ou `en`. Détermine la langue de l'interface ET des
  emails envoyés à votre adresse.
- **Fuseau horaire** — par exemple `Europe/Paris`, `Africa/Porto-Novo`.

> **Champs non modifiables par vous-même** : `email`, `status`,
> `is_platform_admin`. Ces champs ne sont **pas** dans le formulaire — le
> backend les rejette même si vous tentez de les forcer dans la requête
> (protection mass-assignment, OWASP API3).

Endpoint : `PATCH /api/v1/users/me`.

## 4.2 — Paramètres de l'organisation

Accédez à **Paramètres** via la barre latérale.

### Onglet "Général"

Informations légales et opérationnelles de votre organisation :
- Nom (display name) + nom légal
- Identifiant fiscal (SIRET / EIN / etc.) + N° TVA
- Pays (code ISO α2 — `FR`, `BJ`, `US`, etc.)
- Secteur d'activité
- Site web + description publique
- Adresse postale complète (ligne, ville, code postal)

**Permission requise** : `org:update` (Owner ou Admin).

Le bouton **Enregistrer** envoie un `PATCH /api/v1/orgs/{id}` avec seulement
les champs modifiables. Le `plan`, `max_members`, `requires_mfa` ne sont
**pas** modifiables via cet endpoint (séparation des préoccupations) — ils
seront gérés dans l'onglet **Facturation** quand celui-ci sera prêt.

### Onglet "Audit logs"

Affiche les 50 dernières entrées du journal d'audit de votre organisation,
paginé. Chaque entrée contient :
- Horodatage UTC
- Action (`organization.updated`, `role.assigned`, `user.deletion_requested`,
  etc.)
- Type et ID de la cible
- Sévérité (`info` / `warning` / `critical`)
- Adresse IP source

**Permission requise** : `audit:read` (Owner, Admin, Auditeur).

Voir le module 6 pour les détails sur l'intégrité du journal.

### Onglet "Conformité"

Affiche l'état de signature de la charte de sécurité :
- Signée ou non
- Version exacte signée vs version courante (si une nouvelle charte a été
  publiée, vous serez prévenu·e ici)
- Langue (FR / EN)
- Méthode (code OTP ou signature en ligne)
- Horodatage UTC

Lien direct vers **Droit à l'effacement** — voir module 6.

### Onglets "Clés API" / "Webhooks" / "Facturation"

**Pas encore disponibles** dans cette version. Marqués "bientôt" — le
backend pour ces fonctionnalités est en préparation.

## 4.3 — Préférences UI (locales au navigateur)

Ces préférences sont stockées dans `localStorage` et **non synchronisées
avec le backend** (pour l'instant) :
- Thème **sombre / clair**
- Densité (compact / normal / spacieux)
- Couleur d'accent

Bascule via les icônes en haut à droite de chaque page.

## 4.4 — Supprimer mon compte (RGPD Art. 17)

Voir module 6 — **Droit à l'effacement**. C'est une action sensible qui
nécessite une ré-authentification.
