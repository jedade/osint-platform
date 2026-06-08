# 1 — Premiers pas

## 1.1 — Créer un compte

Depuis la page d'accueil, cliquez sur **Démarrer**. Vous arrivez sur le
formulaire d'inscription.

Renseignez :
- **Email** — sera votre identifiant. Insensible à la casse.
- **Mot de passe** — minimum 12 caractères, maximum 128. Aucune règle de
  composition (pas besoin d'1 majuscule + 1 chiffre + 1 symbole) : OSINTIA
  applique la politique NIST 800-63B-4 §5.1.1.2, plus moderne et plus sûre.
  Le mot de passe est testé contre les corpus de fuites publics (Have I Been
  Pwned, par k-anonymity — votre mot de passe ne quitte jamais votre
  navigateur).
- **Nom complet** — utilisé dans l'interface et les emails.
- **Nom de l'organisation** (optionnel) — si vide, une organisation
  personnelle est créée automatiquement.

À la soumission :
- L'organisation est créée, vous en êtes désigné·e **Owner**.
- Un email de vérification est envoyé à l'adresse fournie.
- Vous êtes redirigé·e vers un écran "vérifiez votre boîte mail".

**Aucun token d'accès n'est délivré tant que l'email n'est pas vérifié.**

## 1.2 — Vérifier votre email

Ouvrez l'email envoyé par OSINTIA. Il contient un bouton **Vérifier mon
email** et un lien de secours.

Le lien est valide **24 heures** et n'est utilisable qu'une fois.

Une fois cliqué, votre compte est activé. Vous pouvez vous connecter.

> **En environnement de développement local**, les emails sont capturés par
> MailHog : ouvrez <http://localhost:8025> pour voir l'email et copier le
> lien.

## 1.3 — Se connecter

Sur l'écran de connexion :
- Saisissez email + mot de passe.
- (Optionnel) Le navigateur va envoyer un **device fingerprint** pour lier la
  session à cet appareil.

### Trois résultats possibles

#### Connexion directe (AAL1)
Si la MFA n'est pas activée sur votre compte, vous obtenez immédiatement vos
tokens et êtes redirigé·e vers l'onboarding ou le dashboard.

#### MFA requise (AAL2)
Si vous avez activé la MFA, ou si votre organisation l'impose, OSINTIA :
1. Envoie un code à 6 chiffres par email
2. Ouvre l'écran **Vérification en deux étapes**
3. Le code expire en **10 minutes** (NIST §5.1.3.3)
4. Maximum **5 tentatives** par challenge

Saisissez le code → vous êtes connecté·e en AAL2 (assurance plus forte).

#### Compte verrouillé
Après **5 échecs consécutifs**, le compte est verrouillé 15 minutes. Après
10 échecs, 1 heure. Après 20, 24 heures (NIST §5.2.2). Le message d'erreur
reste générique : OSINTIA ne dit jamais "votre email n'existe pas" vs "mot
de passe incorrect" (protection anti-énumération).

## 1.4 — Le menu langue / thème

En haut à droite, vous trouvez :
- **FR / EN** — bascule la langue de l'interface. Votre choix est persisté
  dans le navigateur.
- **Lune / Soleil** — bascule entre thème sombre et clair.

Les emails sont envoyés dans votre langue configurée.

## 1.5 — Mot de passe oublié

Sur l'écran de connexion, cliquez **Mot de passe oublié**.

- Saisissez votre email.
- OSINTIA répond toujours **200 OK** (anti-énumération — la réponse est
  identique que le compte existe ou non).
- Si le compte existe ET que l'email est vérifié, vous recevez un lien.
- Le lien est valide **1 heure**, à usage unique.
- En définissant un nouveau mot de passe, **toutes vos sessions actives sont
  révoquées** sur tous les appareils — vous devrez vous reconnecter.

## 1.6 — Se déconnecter

- **Déconnecter** (dans le menu utilisateur) — révoque la session courante
  uniquement.
- **Déconnecter tous les appareils** — révoque toutes vos sessions actives,
  utile si vous suspectez un accès non autorisé.
