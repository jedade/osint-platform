// Policy bodies (FR / EN). Pulled out of the component so they stay easy to
// hand-edit by legal/comms without touching JSX.

export interface PolicySection {
  title: string;
  paragraphs: string[];
  list?: string[];
}

export const POLICY_FR: PolicySection[] = [
  {
    title: "1. Préambule",
    paragraphs: [
      "OSINTIA est une plateforme de renseignement d'origine sources ouvertes (OSINT) qui agrège des informations publiques relatives à des actifs numériques (domaines, IP, certificats, comptes publics, dépôts de code, etc.). Toutes les sources interrogées sont passives : aucun trafic n'est envoyé directement aux actifs ciblés.",
      "Cette charte définit le cadre d'usage acceptable et les obligations des utilisateurs et organisations utilisatrices de la plateforme.",
    ],
  },
  {
    title: "2. Engagements de l'utilisateur",
    paragraphs: ["En utilisant OSINTIA, votre organisation s'engage formellement à :"],
    list: [
      "N'investiguer que des actifs qu'elle possède, contrôle, ou pour lesquels elle dispose d'une autorisation écrite explicite (mandat de pentest, contrat de bug bounty, mission d'audit, accord d'investigation).",
      "Ne pas utiliser les résultats à des fins illégales, malveillantes, ou portant atteinte à la vie privée de tiers (doxxing, harcèlement, surveillance non consentie).",
      "Respecter les lois applicables, notamment le RGPD pour les données personnelles éventuellement collectées par des sources tierces.",
      "Protéger ses propres identifiants OSINTIA (mot de passe, MFA, clés API) et signaler toute compromission présumée dans les 24h.",
      "Ne pas tenter de contourner les limites techniques de la plateforme (rate limits, isolation tenant, contrôles d'accès).",
    ],
  },
  {
    title: "3. Sources & traitement des données",
    paragraphs: [
      "OSINTIA n'effectue aucune action active sur les cibles : aucun scan de ports, aucune requête DNS directe, aucun téléchargement de fichier depuis la cible, aucun envoi d'email, aucun phishing. Les données proviennent exclusivement de sources publiques agrégées (CT logs, Shodan, Censys, Wayback Machine, GitHub public, registres WHOIS/RDAP, etc.).",
      "Les résultats produits par les KPI Analyzers IA sont ancrés sur les sources brutes : chaque affirmation est traçable jusqu'à l'élément collecté. Aucune inférence non sourcée n'est restituée.",
    ],
  },
  {
    title: "4. Données personnelles & RGPD",
    paragraphs: [
      "Certaines sources OSINT (WHOIS historique, fuites de credentials, dépôts publics) peuvent contenir des données à caractère personnel. Votre organisation est responsable du traitement de ces données dans le cadre de ses propres obligations RGPD (base légale, durée de conservation, droit à l'effacement).",
      "OSINTIA fournit les outils pour exporter, anonymiser et supprimer les données collectées, mais ne détermine pas les finalités du traitement, qui restent à votre charge.",
    ],
  },
  {
    title: "5. Audit & traçabilité",
    paragraphs: [
      "Toute action sensible effectuée sur OSINTIA (lancement de scan, accès à un rapport, modification de rôle, suppression d'actif) est journalisée dans un log d'audit append-only avec chaîne d'intégrité par hash. Ce journal est consultable par les administrateurs de votre organisation et peut être exporté.",
      "Votre signature de cette charte est elle-même horodatée et inscrite dans le journal d'audit immutable.",
    ],
  },
  {
    title: "6. Limitation de responsabilité",
    paragraphs: [
      "OSINTIA est fournie sans garantie d'exhaustivité ou de précision absolue. Les sources tierces peuvent contenir des informations obsolètes, partielles ou incorrectes. Toute décision opérationnelle (alerte client, takedown, déclenchement d'incident) reste de la responsabilité de l'utilisateur.",
      "La plateforme se réserve le droit de suspendre l'accès en cas d'usage manifestement contraire à cette charte, après notification écrite.",
    ],
  },
  {
    title: "7. Acceptation",
    paragraphs: [
      "En signant ci-dessous, votre organisation reconnaît avoir lu, compris et accepté l'intégralité de cette charte. La signature électronique est valable au titre du règlement eIDAS (UE 910/2014).",
    ],
  },
];

export const POLICY_EN: PolicySection[] = [
  {
    title: "1. Preamble",
    paragraphs: [
      "OSINTIA is an open-source intelligence (OSINT) platform that aggregates public information about digital assets (domains, IPs, certificates, public accounts, code repositories, etc.). All queried sources are passive: no traffic is sent directly to the targeted assets.",
      "This charter defines the acceptable use framework and obligations of users and organizations using the platform.",
    ],
  },
  {
    title: "2. User commitments",
    paragraphs: ["By using OSINTIA, your organization formally commits to:"],
    list: [
      "Only investigate assets it owns, controls, or for which it holds explicit written authorization (pentest mandate, bug bounty contract, audit mission, investigation agreement).",
      "Not use results for illegal, malicious purposes, or for invading third-party privacy (doxxing, harassment, non-consensual surveillance).",
      "Comply with applicable laws, notably GDPR for personal data potentially collected by third-party sources.",
      "Protect its own OSINTIA credentials (password, MFA, API keys) and report any suspected compromise within 24h.",
      "Not attempt to circumvent the platform's technical limits (rate limits, tenant isolation, access controls).",
    ],
  },
  {
    title: "3. Sources & data processing",
    paragraphs: [
      "OSINTIA performs no active action on targets: no port scans, no direct DNS queries, no file downloads from the target, no emails sent, no phishing. Data comes exclusively from aggregated public sources (CT logs, Shodan, Censys, Wayback Machine, public GitHub, WHOIS/RDAP registries, etc.).",
      "Results produced by AI KPI Analyzers are anchored in raw sources: each statement is traceable to a collected element. No unsourced inference is returned.",
    ],
  },
  {
    title: "4. Personal data & GDPR",
    paragraphs: [
      "Some OSINT sources (historical WHOIS, credential leaks, public repositories) may contain personal data. Your organization is responsible for processing this data within its own GDPR obligations (legal basis, retention period, right to erasure).",
      "OSINTIA provides tools to export, anonymize and delete collected data, but does not determine processing purposes, which remain your responsibility.",
    ],
  },
  {
    title: "5. Audit & traceability",
    paragraphs: [
      "Every sensitive action performed on OSINTIA (scan launch, report access, role modification, asset deletion) is logged in an append-only audit log with hash-chained integrity. This log is accessible to your organization's administrators and can be exported.",
      "Your signature of this charter is itself timestamped and inscribed in the immutable audit log.",
    ],
  },
  {
    title: "6. Liability limitation",
    paragraphs: [
      "OSINTIA is provided without warranty of absolute completeness or accuracy. Third-party sources may contain obsolete, partial or incorrect information. Any operational decision (client alert, takedown, incident trigger) remains the user's responsibility.",
      "The platform reserves the right to suspend access in case of manifestly contrary use of this charter, after written notice.",
    ],
  },
  {
    title: "7. Acceptance",
    paragraphs: [
      "By signing below, your organization acknowledges having read, understood and accepted this charter in full. Electronic signature is valid under eIDAS regulation (EU 910/2014).",
    ],
  },
];