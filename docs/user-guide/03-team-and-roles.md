# 3 — Équipe & permissions

Accédez à la page **Équipe** depuis la barre latérale. Elle affiche :
- La liste des membres avec leur rôle et leur date d'arrivée
- Les invitations en attente
- Le catalogue de rôles disponibles dans votre organisation

## 3.1 — Les rôles système

OSINTIA fournit **5 rôles système** prêts à l'emploi. Chacun est un agrégat
de permissions définies au catalogue.

| Rôle | Description | Cas d'usage typique |
|---|---|---|
| **Owner** | Contrôle complet, y compris la suppression de l'organisation. Au moins un Owner doit toujours exister. | Fondateur·trice, responsable légal·e. |
| **Admin** | Tout sauf supprimer l'org et gérer la facturation. | Responsable opérationnel·le. |
| **Analyste** | Lancer des scans, voir les rapports, exporter. | Membre actif·ve de l'équipe d'investigation. |
| **Auditeur** | Lecture seule sur tout, y compris les audit logs. | Auditeur·trice externe, DPO. |
| **Membre** | Lecture seule sur scans et rapports. | Stagiaire, observateur·trice. |

> Le catalogue de permissions est consultable dans **Paramètres → Conformité**
> ou via `GET /api/v1/permissions`.

## 3.2 — Inviter un membre

**Permission requise** : `users:invite` (Owner ou Admin).

1. Cliquez **Inviter** en haut à droite de la page Équipe.
2. Saisissez l'email + sélectionnez le rôle.
3. Un email d'invitation est envoyé.

Le token contenu dans l'email est :
- Valide **7 jours**
- À usage unique
- Hashé en SHA-256 côté serveur — la valeur en clair ne quitte jamais le mail

Vous **ne pouvez pas** envoyer une deuxième invitation au même email tant que
la première est en attente. Révoquez d'abord, puis ré-invitez.

### Côté invité·e

L'invité·e clique le lien, qui ouvre la page de connexion :
- S'il/elle a déjà un compte OSINTIA avec ce **même email**, il/elle est
  ajouté·e à l'organisation directement.
- Sinon, on lui propose de créer un compte. **Le compte doit avoir le même
  email que l'invitation** (protection anti-redirection).

L'acceptation crée une entrée d'audit `invitation.accepted`.

## 3.3 — Changer le rôle d'un membre

**Permission requise** : `roles:assign` (Owner ou Admin).

Dans la table des membres, le rôle est un menu déroulant. Le changement est
immédiat — l'audit log enregistre l'ancien et le nouveau rôle.

### Invariant "dernier owner"

OSINTIA **refuse** de :
- Retirer le rôle Owner du dernier Owner (vous devez d'abord promouvoir
  quelqu'un d'autre).
- Retirer le dernier Owner de l'organisation.

C'est une protection structurelle : sans Owner, l'organisation devient
ingérable. L'erreur retournée est `BUSINESS_RULE_VIOLATED` (HTTP 422).

## 3.4 — Retirer un membre

**Permission requise** : `users:remove` (Owner ou Admin).

Cliquez l'icône poubelle à côté du membre. Confirmez.

Le retrait :
- Supprime la membership (le membre n'a plus accès à votre organisation)
- N'affecte **pas** son compte OSINTIA — il peut rejoindre d'autres
  organisations
- Est journalisé en `severity=warning`

## 3.5 — Révoquer une invitation en attente

À côté de chaque invitation pending, le bouton **Révoquer** invalide le
token. L'invité·e qui tenterait de l'utiliser obtiendra `401 invalid or used
invitation`.

## 3.6 — Rôles personnalisés

Pas encore disponible dans l'interface. Le backend supporte les rôles
custom par organisation (`organization_id IS NOT NULL`) et la création
arrivera dans une prochaine version.

## 3.7 — Voir vos propres permissions

Dans la barre latérale, votre nom + rôle sont affichés. Pour le détail :
`GET /api/v1/users/me` renvoie le champ `active_organization.permissions[]`.
