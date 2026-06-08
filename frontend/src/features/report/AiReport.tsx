import type { ReactNode } from "react";
import { Icon } from "@/components/Icon";
import { Card, Pill, Cite } from "@/components/UI";

export function AiReport() {
  return (
    <div>
      <div className="page-header">
        <div>
          <div className="faint" style={{ fontSize: 12, marginBottom: 4 }}>Rapport généré · acme.com</div>
          <h1 className="page-title">
            Rapport d'investigation <Pill variant="ai" dot>IA · v3.2</Pill>
          </h1>
          <div className="page-subtitle">
            Synthèse de 187 findings sur 47 moteurs · ancré sur 312 sources passives
          </div>
        </div>
        <div className="page-header-actions">
          <button className="btn"><Icon name="copy" size={13} /> Exporter PDF</button>
          <button className="btn"><Icon name="send" size={13} /> Partager</button>
          <button className="btn ai"><Icon name="sparkles" size={13} /> Régénérer</button>
        </div>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 280px", gap: 24 }}>
        <article style={{ fontSize: 14.5, lineHeight: 1.75, maxWidth: 720 }}>
          <h2 className="serif" style={{ fontSize: 28, fontWeight: 400, margin: "0 0 14px", letterSpacing: "-0.01em" }}>
            Résumé exécutif
          </h2>
          <p className="muted" style={{ fontSize: 15 }}>
            L'analyse passive de <b style={{ color: "var(--text)" }}>acme.com</b> révèle une surface d'attaque élargie par <span className="ai-hl">trois changements survenus dans les 7 derniers jours</span>. Le score de risque global passe de 56 à <b style={{ color: "var(--critical)" }}>72/100</b>, principalement à cause d'une fuite de credentials et d'un sous-domaine obsolète encore actif.
          </p>

          <ReportSection title="Constats critiques" badge="3" variant="critical">
            <p>
              <b>1. Sous-domaine oublié actif depuis 2019.</b> Le sous-domaine{" "}
              <span className="mono ai-hl">staging-old.acme.com</span> répond toujours sur <span className="mono">198.51.100.12</span> et tourne sous Apache 2.2.15 (release 2010, EOL depuis 2017) <Cite src="Sub#42" /><Cite src="Shodan#11" />. Cette version cumule <b>14 CVE</b> dont 2 RCE non corrigées. Risque immédiat d'exploitation.
            </p>
            <p>
              <b>2. Clé AWS active exposée publiquement.</b> Une clé d'accès <span className="mono">AKIA...REDACTED</span> est présente dans le commit <span className="mono">3f9a12c</span> du dépôt public <span className="mono">acme-backend</span> <Cite src="Leak#A12" />. Le compte associé dispose des permissions <b>S3</b> et <b>IAM</b> en lecture/écriture. <span className="ai-hl">Invalidation immédiate recommandée</span>.
            </p>
            <p>
              <b>3. Domaine typosquat enregistré.</b> Le domaine <span className="mono">acrne.com</span> (n remplaçant le m) a été enregistré il y a 4 jours via Namecheap, avec un certificat Let's Encrypt déjà émis <Cite src="Typo#3" /><Cite src="CT#88" />. Aucun MX configuré encore, mais surveillance recommandée.
            </p>
          </ReportSection>

          <ReportSection title="Constats notables" badge="11" variant="warning">
            <p>
              La <b>politique DMARC</b> reste en mode <span className="mono">p=none</span> <Cite src="DNS-TXT" />, ce qui autorise les emails frauduleux à atteindre les destinataires. Couplée au domaine typosquat ci-dessus, cette configuration constitue un vecteur de phishing crédible.
            </p>
            <p>
              Une <b>suite de chiffrement faible</b> (<span className="mono">TLS_RSA_WITH_3DES_EDE_CBC_SHA</span>) est encore acceptée sur <span className="mono">api.acme.com</span> <Cite src="TLS#88" />. À désactiver pour atteindre une note A sur SSL Labs.
            </p>
            <p>
              Le <b>port 8080</b> est ouvert sur <span className="mono">203.0.113.45</span> et expose un Apache Tomcat 9.0.62 (CVE-2022-25762, DoS) <Cite src="Shodan#7" />.
            </p>
          </ReportSection>

          <ReportSection title="Recommandations prioritaires" variant="ai">
            <ol style={{ paddingLeft: 22, margin: 0 }}>
              <li><b>Invalider la clé AWS</b> dans le commit 3f9a12c et purger l'historique du dépôt (avant 24h).</li>
              <li><b>Décommissionner staging-old.acme.com</b> ou le placer derrière un WAF (avant 48h).</li>
              <li><b>Durcir DMARC</b> à <span className="mono">p=quarantine</span> puis <span className="mono">p=reject</span> (sur 4 semaines).</li>
              <li><b>Surveiller acrne.com</b> pour configuration MX et SSL (alerte automatique configurée).</li>
              <li><b>Mettre à jour Tomcat</b> et désactiver les suites de chiffrement faibles (avant 1 semaine).</li>
            </ol>
          </ReportSection>

          <div
            style={{
              padding: 16, background: "var(--surface)", borderRadius: 8, marginTop: 24,
              fontSize: 12.5, color: "var(--text-faint)", display: "flex", gap: 10,
            }}
          >
            <Icon name="lock" size={14} style={{ marginTop: 2, flexShrink: 0 }} />
            <div>
              Ce rapport a été généré par OSINTIA à partir de 312 sources passives uniquement (DNS publics, CT logs, archives web, Shodan, GitHub public). Aucune connexion active n'a été établie avec la cible. Toutes les affirmations sont ancrées sur des sources citées — cliquez sur les badges pour voir les données brutes.
            </div>
          </div>
        </article>

        <aside style={{ position: "sticky", top: 20, alignSelf: "flex-start" }}>
          <Card title="Sommaire">
            <div style={{ padding: 10, fontSize: 12.5 }}>
              <a className="nav-item active" style={{ padding: "5px 8px" }}>Résumé exécutif</a>
              <a className="nav-item" style={{ padding: "5px 8px" }}>Constats critiques (3)</a>
              <a className="nav-item" style={{ padding: "5px 8px" }}>Constats notables (11)</a>
              <a className="nav-item" style={{ padding: "5px 8px" }}>Recommandations</a>
              <a className="nav-item" style={{ padding: "5px 8px" }}>Annexes</a>
            </div>
          </Card>
          <Card title="Métadonnées" style={{ marginTop: 14 }}>
            <div style={{ padding: 12, fontSize: 12 }}>
              <MetaRow k="Cible" v="acme.com" />
              <MetaRow k="Généré" v="il y a 12 min" />
              <MetaRow k="Modèle IA" v="claude-haiku-4" />
              <MetaRow k="Sources" v="312" />
              <MetaRow k="Findings" v="187" />
              <MetaRow k="Confiance moy." v="91%" />
              <MetaRow k="Prompt v." v="3.2.1" />
            </div>
          </Card>
        </aside>
      </div>
    </div>
  );
}

interface ReportSectionProps {
  title: string;
  badge?: string;
  variant: "critical" | "warning" | "ai";
  children: ReactNode;
}

function ReportSection({ title, badge, variant, children }: ReportSectionProps) {
  const colors: Record<ReportSectionProps["variant"], string> = {
    critical: "var(--critical)",
    warning: "var(--warning)",
    ai: "var(--ai)",
  };
  return (
    <section style={{ marginTop: 28 }}>
      <h3
        style={{
          fontSize: 17, fontWeight: 600, margin: "0 0 12px",
          display: "flex", alignItems: "center", gap: 8,
          color: colors[variant],
        }}
      >
        <span style={{ width: 4, height: 18, background: colors[variant], borderRadius: 2 }} />
        {title}
        {badge && <Pill variant={variant === "ai" ? "ai" : variant}>{badge}</Pill>}
      </h3>
      {children}
    </section>
  );
}

function MetaRow({ k, v }: { k: string; v: string }) {
  return (
    <div
      style={{
        display: "flex", justifyContent: "space-between",
        padding: "4px 0", borderBottom: "1px solid var(--border-subtle)",
      }}
    >
      <span className="faint">{k}</span>
      <span className="mono">{v}</span>
    </div>
  );
}
