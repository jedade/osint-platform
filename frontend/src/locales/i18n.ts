// OSINTIA i18n — FR / EN. Mirrors the design prototype's i18n bundle.
// Strict structure kept identical so subtree access (t.side.dashboard) survives
// the JSX → TSX port.

export type Lang = "fr" | "en";

export interface Translations {
  nav: {
    product: string; engines: string; ai: string; selfHost: string;
    pricing: string; docs: string; about: string;
    signIn: string; start: string;
  };
  hero: {
    eyebrow1: string; eyebrow2: string; eyebrow3: string;
    h1Line1: string; h1Accent: string; h1Quiet: string;
    lede: string;
    ctaStart: string; ctaDemo: string;
    metaOss: string; metaSoc: string; metaCard: string;
    customers: string; live: string;
  };
  sec: {
    problem: string; engines: string; ai: string;
    how: string; compare: string; pricing: string; trust: string;
  };
  side: {
    investigation: string; organization: string; discover: string;
    dashboard: string; targets: string; launch: string;
    scans: string; reports: string; graph: string;
    inventory: string; framework: string; team: string; settings: string;
    platform: string; authDemo: string;
    landing: string; logout: string;
    myAccount: string; viewBilling: string;
  };
  auth: {
    signInTitle: string; signInSub: string;
    email: string; password: string;
    forgot: string; signIn: string; or: string;
    withGoogle: string; withMicrosoft: string; withGithub: string;
    noAccount: string; createOrg: string;
    registerTitle: string; registerSub: string;
    fullName: string; orgName: string; pwHelp: string;
    createAccount: string;
    already: string; signInLink: string;
    mfaTitle: string; mfaSub: string; mfaSubEnd: string;
    mfaVerify: string; mfaBack: string; mfaResend: string;
    mfaWarn: string; mfaWarnEnd: string;
    planTitle: string; planSub: string; planContinue: string; planTrial: string;
    brand1: string; brand2: string; brandSub: string;
  };
  common: { backToApp: string };
}

export const OSINTIA_I18N: Record<Lang, Translations> = {
  fr: {
    nav: {
      product: "Produit", engines: "Moteurs", ai: "IA", selfHost: "Self-host",
      pricing: "Tarifs", docs: "Docs", about: "À propos",
      signIn: "Se connecter", start: "Démarrer",
    },
    hero: {
      eyebrow1: "v1.0", eyebrow2: "47 moteurs OSINT", eyebrow3: "0 ping",
      h1Line1: "L'OSINT, avec un", h1Accent: "coéquipier IA",
      h1Quiet: "qui creuse avec vous.",
      lede: "Orchestrez 47 moteurs OSINT passifs sur n'importe quelle cible. L'IA agrège, déduplique, croise — et produit un rapport narratif ancré sur les sources brutes. Aucune connexion active à la cible.",
      ctaStart: "Démarrer gratuitement", ctaDemo: "Voir une démo (2 min)",
      metaOss: "AGPL · self-host gratuit", metaSoc: "SOC 2 ready", metaCard: "Sans CB",
      customers: "DÉJÀ UTILISÉ PAR DES ÉQUIPES DE",
      live: "EN DIRECT — ÉCHANTILLON DES DERNIERS FINDINGS",
    },
    sec: {
      problem: "Le problème", engines: "Les 47 moteurs", ai: "L'IA coéquipier",
      how: "Comment ça marche", compare: "Comparaison", pricing: "Tarifs",
      trust: "Conformité & sécurité",
    },
    side: {
      investigation: "Investigation", organization: "Organisation", discover: "Découverte",
      dashboard: "Dashboard", targets: "Cibles", launch: "Lancer un scan",
      scans: "Scans actifs", reports: "Rapports IA", graph: "Graphe d'entités",
      inventory: "Inventaire", framework: "OSINT Framework", team: "Équipe", settings: "Paramètres",
      platform: "Admin plateforme", authDemo: "Flux Auth (démo)",
      landing: "Landing publique", logout: "Se déconnecter",
      myAccount: "Mon compte", viewBilling: "Facturation",
    },
    auth: {
      signInTitle: "Connexion", signInSub: "Accédez à votre espace organisation.",
      email: "Email professionnel", password: "Mot de passe",
      forgot: "Mot de passe oublié ?", signIn: "Se connecter", or: "OU",
      withGoogle: "Continuer avec Google", withMicrosoft: "Continuer avec Microsoft", withGithub: "Continuer avec GitHub",
      noAccount: "Pas encore de compte ?", createOrg: "Créer une organisation",
      registerTitle: "Créer votre organisation", registerSub: "2 minutes pour démarrer votre première investigation.",
      fullName: "Nom complet", orgName: "Nom de l'organisation",
      pwHelp: "Vérifié contre HaveIBeenPwned · Argon2id · NIST 800-63B-4",
      createAccount: "Créer mon compte",
      already: "Déjà inscrit ?", signInLink: "Se connecter",
      mfaTitle: "Vérification en deux étapes",
      mfaSub: "Un code à 6 chiffres a été envoyé à",
      mfaSubEnd: "Il expire dans 10 minutes.",
      mfaVerify: "Vérifier", mfaBack: "← Retour", mfaResend: "Renvoyer le code",
      mfaWarn: "Tentative depuis Paris · Chrome · 91.x.x.x. Si ce n'est pas vous,",
      mfaWarnEnd: "bloquez votre compte",
      planTitle: "Choisissez votre formule",
      planSub: "Vous pourrez changer à tout moment. Pas de carte requise pour l'essai.",
      planContinue: "Continuer vers mon dashboard",
      planTrial: "14 jours d'essai gratuit",
      brand1: "Investigation OSINT,", brand2: "avec un coéquipier IA.",
      brandSub: "47 moteurs passifs, un rapport narratif ancré sur les sources, et un copilot pour creuser.",
    },
    common: { backToApp: "← Retour à l'app" },
  },
  en: {
    nav: {
      product: "Product", engines: "Engines", ai: "AI", selfHost: "Self-host",
      pricing: "Pricing", docs: "Docs", about: "About",
      signIn: "Sign in", start: "Get started",
    },
    hero: {
      eyebrow1: "v1.0", eyebrow2: "47 OSINT engines", eyebrow3: "0 ping",
      h1Line1: "OSINT, with an", h1Accent: "AI teammate",
      h1Quiet: "that digs with you.",
      lede: "Run 47 passive OSINT engines on any target. The AI aggregates, deduplicates, cross-references — and produces a narrative report grounded in raw sources. Never an active connection to the target.",
      ctaStart: "Start for free", ctaDemo: "Watch demo (2 min)",
      metaOss: "AGPL · free self-host", metaSoc: "SOC 2 ready", metaCard: "No credit card",
      customers: "TRUSTED BY TEAMS AT",
      live: "LIVE — A SAMPLE OF LATEST FINDINGS",
    },
    sec: {
      problem: "The problem", engines: "The 47 engines", ai: "AI teammate",
      how: "How it works", compare: "Comparison", pricing: "Pricing",
      trust: "Compliance & security",
    },
    side: {
      investigation: "Investigation", organization: "Organization", discover: "Discover",
      dashboard: "Dashboard", targets: "Targets", launch: "New scan",
      scans: "Active scans", reports: "AI Reports", graph: "Entity graph",
      inventory: "Inventory", framework: "OSINT Framework", team: "Team", settings: "Settings",
      platform: "Platform admin", authDemo: "Auth flow (demo)",
      landing: "Public landing", logout: "Sign out",
      myAccount: "Account", viewBilling: "Billing",
    },
    auth: {
      signInTitle: "Sign in", signInSub: "Access your organization workspace.",
      email: "Work email", password: "Password",
      forgot: "Forgot password?", signIn: "Sign in", or: "OR",
      withGoogle: "Continue with Google", withMicrosoft: "Continue with Microsoft", withGithub: "Continue with GitHub",
      noAccount: "No account yet?", createOrg: "Create an organization",
      registerTitle: "Create your organization", registerSub: "2 minutes to start your first investigation.",
      fullName: "Full name", orgName: "Organization name",
      pwHelp: "Checked against HaveIBeenPwned · Argon2id · NIST 800-63B-4",
      createAccount: "Create account",
      already: "Already registered?", signInLink: "Sign in",
      mfaTitle: "Two-factor verification",
      mfaSub: "A 6-digit code was sent to",
      mfaSubEnd: "It expires in 10 minutes.",
      mfaVerify: "Verify", mfaBack: "← Back", mfaResend: "Resend code",
      mfaWarn: "Attempt from Paris · Chrome · 91.x.x.x. If this isn't you,",
      mfaWarnEnd: "lock your account",
      planTitle: "Choose your plan",
      planSub: "You can change anytime. No credit card needed for trial.",
      planContinue: "Continue to my dashboard",
      planTrial: "14-day free trial",
      brand1: "OSINT investigation,", brand2: "with an AI teammate.",
      brandSub: "47 passive engines, a narrative report anchored in sources, and a copilot to dig deeper.",
    },
    common: { backToApp: "← Back to app" },
  },
};