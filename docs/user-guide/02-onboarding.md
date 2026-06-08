# 2 — Onboarding

Après votre première connexion réussie, OSINTIA vous fait suivre un parcours
d'onboarding en 4 étapes. Ce parcours est obligatoire pour utiliser la
plateforme.

```
[1. Compte]  →  [2. Plan]  →  [3. Politique]  →  [4. Tour]
   ✓             à venir       à venir            à venir
```

L'avancement est sauvegardé côté serveur — si vous fermez l'onglet, vous
reprenez là où vous en étiez à la prochaine connexion.

## 2.1 — Étape 2 : Choisir un plan

Trois plans à l'écran. Pour le moment, en version dev, tous se comportent
comme **Community** (gratuit, sans limite). Le système de quotas est en
préparation.

Cliquez sur le plan désiré → l'étape passe à validée.

Endpoint : `POST /api/v1/orgs/{id}/onboarding/complete-step` avec
`{"step":"plan"}`.

## 2.2 — Étape 3 : Signer la charte de sécurité

C'est l'étape **clé** sur le plan légal. La signature de la charte est ce
qui engage votre organisation au titre :
- du **RGPD Art. 7** (consentement éclairé)
- d'**eIDAS UE 910/2014** (signature électronique simple)
- de la **Loi 2017-20 portant Code du numérique en République du Bénin**, Art.
  269 et suivants (signature électronique simple)

### Lecture obligatoire

Le panneau de gauche affiche la charte en **français ou anglais** selon votre
langue. Vous devez **scroller jusqu'au bout** pour activer le bouton de
signature — c'est une exigence de consentement éclairé.

### Deux méthodes de signature

Vous avez le choix :

#### Méthode A — Code par email (OTP)
Cliquez **Code par email**. Un code à 6 chiffres est envoyé à votre adresse.
- Valide 10 minutes.
- Max 5 tentatives par code.
- Si erreur, demandez un nouveau code.

#### Méthode B — Signature en ligne
Tapez le nom exact de votre organisation. Vérification timing-safe,
insensible à la casse. Cette méthode exige une AAL2 (vous devez vous être
authentifié·e récemment avec MFA).

Quelle que soit la méthode :
- L'horodatage UTC, votre IP, votre user-agent, la version de la charte et
  la locale sont enregistrés dans le **journal d'audit immutable**.
- Un email de confirmation vous est envoyé.
- L'entrée d'audit a la sévérité `critical` — non purgeable.

> **Permissions requises** : seul le **Owner** de l'organisation peut signer.
> La charte engage la personne morale entière.

## 2.3 — Étape 4 : Tour de la plateforme

Visite guidée de l'interface. Strictement informative — aucune donnée n'est
modifiée. Cliquez **Terminer** pour la marquer faite et accéder au dashboard.

## 2.4 — Que se passe-t-il si la charte change ?

Si OSINTIA publie une nouvelle version de la charte, votre statut passe en
**"nouvelle version disponible"**. Vous serez redirigé·e vers l'écran de
signature à votre prochaine connexion. La précédente signature reste dans
l'audit log — vous signez la nouvelle version *en plus*.

Vérification de l'état actuel : `GET /api/v1/orgs/{id}/policy/status`.

## 2.5 — Refuser la charte

Si vous cliquez **Refuser**, vous êtes déconnecté·e et l'organisation reste
dans un état **non opérationnel** jusqu'à ce qu'un Owner signe.

Vous pouvez supprimer le compte intégralement à tout moment via
**Paramètres → Conformité → Droit à l'effacement** (voir le module 6).
