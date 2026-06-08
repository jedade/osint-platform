# 5 — Sécurité & MFA

## 5.1 — Mot de passe : politique appliquée

OSINTIA implémente strictement **NIST SP 800-63B-4 §5.1.1.2** :

| Règle | Valeur |
|---|---|
| Longueur minimum | 12 caractères |
| Longueur maximum | 128 caractères |
| Composition (maj / chiffre / symbole obligatoires) | **NON imposée** — phrases de passe acceptées |
| Vérification contre les fuites | OUI (Have I Been Pwned, k-anonymity) |
| Similarité à l'email refusée | OUI (distance Levenshtein < 4) |
| Mots de passe communs refusés | OUI (`password`, `qwerty`, `123456`, etc.) |
| Patterns clavier refusés | OUI (`qwerty`, `azerty`, `12345`) |
| Expiration périodique | **NON** (NIST §5.1.1.3 — mot de passe changé uniquement sur évidence de compromission) |

Hashage côté serveur : **Argon2id**, paramètres `t=3, m=64 MiB, p=4`. Plus
résistant aux ASIC/GPU que bcrypt ou PBKDF2.

## 5.2 — MFA (Multi-Factor Authentication)

### État actuel

OSINTIA utilise une **MFA par email** (out-of-band, conforme NIST §5.1.3).
TOTP et WebAuthn sont prévus dans une prochaine version.

### Activation MFA

Pour le moment, l'activation est faite par défaut au niveau organisation
(via `FEATURE_MFA_ENFORCE_ON_ORG`). Une UI utilisateur pour activer/
désactiver individuellement arrivera prochainement.

### Flow MFA au login

1. Saisie email + mot de passe → succès
2. OSINTIA génère un code à **6 chiffres** via `secrets.randbelow` (CSPRNG)
3. Code envoyé par email avec **votre IP et user-agent** dans le mail
   (alerte au cas où le code arrive sans que vous l'ayez demandé)
4. Saisie du code dans l'écran MFA
5. Le code expire en **10 minutes** (NIST §5.1.3.3)
6. Max **5 tentatives** par challenge
7. Si succès, votre session est en **AAL2** (assurance forte)

### Actions exigeant AAL2

Certaines actions sont refusées si vous êtes seulement en AAL1 :
- Signer la charte de sécurité
- Supprimer votre compte (droit à l'effacement)
- Supprimer l'organisation

Si vous tentez l'une de ces actions en AAL1, OSINTIA retourne `403
INSUFFICIENT_AAL` et le frontend vous propose de vous re-authentifier.

## 5.3 — Ré-authentification pour actions critiques (NIST §7.2)

Même en AAL2, certaines actions exigent que votre dernière **full
authentication** (saisie mot de passe + MFA) date de moins de **12 heures**.
C'est le cas pour :
- Supprimer l'organisation
- Supprimer votre compte
- Signer la charte de sécurité

Si la dernière full auth est trop ancienne, OSINTIA retourne `401
REAUTH_REQUIRED` et le frontend ouvre l'écran de ré-authentification.

## 5.4 — Sessions actives

Chaque connexion crée une **session active** stockée côté serveur avec :
- Empreinte de l'appareil (device_fingerprint)
- IP source
- User-agent
- Date de création
- AAL atteint
- Timeout idle (30 min par défaut)
- Timeout absolu (24h max)

Vous pouvez consulter vos sessions actives et **les terminer** depuis
**Mon compte → Sessions** (UI à venir — l'endpoint backend existe).

### Refresh token rotation

Quand votre token d'accès expire (toutes les 15 minutes), votre refresh
token est utilisé pour obtenir une nouvelle paire. À chaque rotation :
- L'ancien refresh est révoqué
- Un nouveau est émis dans la **même famille**

Si quelqu'un vole votre refresh token et l'utilise alors que vous l'avez déjà
rotaté, OSINTIA détecte le replay et **révoque toute la famille** — vous
devez vous reconnecter. Vos sessions sur les autres appareils ne sont pas
affectées (chaque appareil a sa propre famille).

## 5.5 — Verrouillage progressif (NIST §5.2.2)

| Échecs consécutifs | Conséquence |
|---|---|
| 1 à 4 | Aucune (compteur en hausse) |
| 5 à 9 | Verrouillage 15 minutes |
| 10 à 19 | Verrouillage 1 heure |
| 20+ | Verrouillage 24 heures |

Le compteur se remet à zéro à chaque connexion réussie. Le message d'erreur
reste générique pour ne pas révéler si l'email existe.

## 5.6 — Anti-énumération

OSINTIA répond exactement la même chose dans ces cas :
- Email inexistant
- Mot de passe incorrect
- Email correct mais non vérifié
- Compte verrouillé

Réponse identique : HTTP 401 avec `code: INVALID_CREDENTIALS`, même timing
(~200ms ± 50ms). Pour la réinitialisation de mot de passe, **toujours**
HTTP 200 — un attaquant ne peut pas distinguer un email existant d'un
inexistant.

## 5.7 — Recommandations utilisateur

- **Utilisez un gestionnaire de mots de passe** (Bitwarden, 1Password,
  KeePassXC). Générez une phrase de passe ≥ 20 caractères.
- **Activez la MFA** dès que possible.
- **Vérifiez l'IP et l'user-agent** dans les emails de MFA : si vous ne les
  reconnaissez pas, changez immédiatement votre mot de passe.
- **Déconnectez-vous des appareils publics**. Ou utilisez **Déconnecter
  partout** depuis un appareil de confiance.
- **Ne partagez jamais votre code MFA** — aucun support OSINTIA ne vous le
  demandera jamais.
