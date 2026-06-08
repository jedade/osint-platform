# Guide utilisateur OSINTIA

Ce guide couvre toutes les fonctionnalités de la plateforme disponibles dans
la version actuelle, dans l'ordre où un utilisateur les rencontre.

Si vous cherchez de la documentation technique (architecture, sécurité,
conformité), voyez [docs/](../) — ce guide-ci s'adresse aux utilisateurs et
administrateurs de la plateforme.

## Sommaire

1. [Premiers pas](01-getting-started.md) — créer un compte, vérifier l'email,
   se connecter, MFA
2. [Onboarding](02-onboarding.md) — choisir un plan, signer la charte de
   sécurité, terminer le tour
3. [Équipe & permissions](03-team-and-roles.md) — inviter, changer un rôle,
   retirer un membre
4. [Compte & paramètres](04-account-and-settings.md) — profil, organisation,
   préférences
5. [Sécurité & MFA](05-security-and-mfa.md) — bonnes pratiques, ré-auth,
   sessions
6. [Conformité & audit](06-compliance.md) — journal d'audit, RGPD, Code du
   numérique du Bénin
7. [Intégration API](07-api-integration.md) — connecter OSINTIA à vos autres
   outils

## Conventions de ce guide

- **Captures d'écran** : remplacées par des descriptions textuelles. Une fois
  votre instance branchée, les écrans correspondent à `https://localhost`
  (dev) ou votre URL de production.
- **Endpoints API** : référencés en tant que `METHOD /api/v1/path` ; ouvrez
  [Scalar](/api/scalar) pour les exécuter en live avec votre token.
- **Permissions requises** : indiquées au début de chaque action sensible.

## Glossaire

| Terme | Définition |
|---|---|
| **Organisation** | Une entité qui investigue ses propres actifs OSINT (entreprise, équipe sécu, association). Chaque utilisateur appartient à au moins une organisation. |
| **Rôle** | Ensemble de permissions. Cinq rôles système : Owner, Admin, Analyste, Auditeur, Membre. |
| **Permission** | Action autorisée, formatée `ressource:action` (ex. `users:invite`, `audit:read`). |
| **AAL** | Authentication Assurance Level — NIST 800-63B. AAL1 = mot de passe seul, AAL2 = mot de passe + MFA. |
| **MFA** | Multi-Factor Authentication. OSINTIA utilise un code à 6 chiffres envoyé par email (méthode out-of-band, conforme NIST §5.1.3). |
| **OTP** | One-Time Password — code à usage unique. Utilisé pour la MFA et pour la signature de la charte de sécurité. |
| **Audit log** | Journal append-only avec chaîne d'intégrité SHA-256. Trace toutes les actions sensibles. |
