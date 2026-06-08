import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { useApp } from "@/lib/AppContext";

interface Plan {
  id: string;
  name: string;
  price: string;
  period?: string;
  tag: string;
  desc: string;
  features: string[];
  highlight?: boolean;
}

export function ChoosePlan() {
  const app = useApp();
  const isEn = app.lang === "en";
  const nav = useNavigate();
  const [selected, setSelected] = useState("team");

  const plans: Plan[] = [
    {
      id: "community", name: "Community",
      price: isEn ? "Free" : "Gratuit",
      tag: "self-host · AGPL",
      desc: isEn ? "For researchers, individual CTI, enthusiasts." : "Pour les chercheurs, CTI individuels, passionnés.",
      features: isEn
        ? ["47 OSINT engines", "Unlimited self-host", "Full API", "1 organization", "Community support"]
        : ["47 moteurs OSINT", "Self-host illimité", "API complète", "1 organisation", "Support communautaire"],
    },
    {
      id: "team", name: "Team",
      price: "49 €",
      period: isEn ? "/ user / month" : "/ utilisateur / mois",
      tag: isEn ? "cloud · recommended" : "cloud · recommandé",
      highlight: true,
      desc: isEn ? "For sec/SOC teams that want to ship without managing infra." : "Pour les équipes sécu et SOC qui veulent du run sans gérer l'infra.",
      features: isEn
        ? ["Everything in Community +", "Managed cloud", "500 scans / month included", "AI Copilot · 5k credits", "SSO + RBAC", "Immutable audit logs", "Email support <24h"]
        : ["Tout Community +", "Cloud managé", "500 scans / mois inclus", "Copilot IA · 5k crédits", "SSO + RBAC", "Audit logs immuables", "Support email <24h"],
    },
    {
      id: "enterprise", name: "Enterprise",
      price: isEn ? "Custom" : "Sur mesure",
      tag: isEn ? "cloud or dedicated" : "cloud ou dédié",
      desc: isEn ? "For large orgs: SAML SSO, MSA, SLA, custom integrations." : "Pour les grands comptes : SAML SSO, MSA, SLA, intégrations sur-mesure.",
      features: isEn
        ? ["Everything in Team +", "SLA 99.9%", "Dedicated region", "SAML / SCIM", "DPA + GDPR", "Dedicated CSM", "24/7 support"]
        : ["Tout Team +", "SLA 99.9%", "Région dédiée", "SAML / SCIM", "DPA + GDPR", "CSM dédié", "Support 24/7"],
    },
  ];

  return (
    <div style={{ minHeight: "100vh", background: "var(--bg)", padding: "40px 24px 80px" }}>
      <div style={{ position: "fixed", top: 20, right: 24, zIndex: 10, display: "flex", gap: 6 }}>
        <button className="btn sm" onClick={() => app.setLang(app.lang === "fr" ? "en" : "fr")}>
          {app.lang.toUpperCase()}
        </button>
        <button className="btn sm" onClick={app.toggleTheme}>
          <Icon name={app.theme === "dark" ? "sun" : "moon"} size={13} />
        </button>
      </div>

      <div
        style={{
          display: "flex", alignItems: "center", gap: 10,
          cursor: "pointer", maxWidth: 1100, margin: "0 auto 48px",
        }}
        onClick={() => nav("/")}
      >
        <div className="brand-mark" />
        <div style={{ fontWeight: 600, letterSpacing: "-0.02em", fontSize: 16 }}>
          OSINT<span style={{ color: "var(--ai)" }}>IA</span>
        </div>
      </div>

      <div
        style={{
          maxWidth: 600, margin: "0 auto 30px",
          display: "flex", alignItems: "center", gap: 12, fontSize: 12,
        }}
      >
        <ProgStep n="1" label={isEn ? "Account" : "Compte"} done />
        <div style={{ flex: 1, height: 1, background: "var(--human)" }} />
        <ProgStep n="2" label={isEn ? "Plan" : "Formule"} active />
        <div style={{ flex: 1, height: 1, background: "var(--border)" }} />
        <ProgStep n="3" label="Dashboard" />
      </div>

      <div style={{ textAlign: "center", maxWidth: 720, margin: "0 auto 50px" }}>
        <h1
          style={{
            fontFamily: "Newsreader, serif", fontWeight: 400, fontSize: 44,
            letterSpacing: "-0.025em", margin: 0, lineHeight: 1.1,
          }}
        >
          {app.t.auth.planTitle}
        </h1>
        <p className="muted" style={{ fontSize: 15, marginTop: 14, lineHeight: 1.55 }}>
          {app.t.auth.planSub}
        </p>
      </div>

      <div
        style={{
          maxWidth: 1100, margin: "0 auto",
          display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 14,
        }}
      >
        {plans.map((p) => (
          <div
            key={p.id}
            onClick={() => setSelected(p.id)}
            className={`plan-card ${selected === p.id ? "plan-selected" : ""} ${p.highlight ? "plan-highlight" : ""}`}
          >
            {p.highlight && <div className="ln-price-badge">{isEn ? "Recommended" : "Recommandé"}</div>}
            <div className="ln-price-tag">{p.tag}</div>
            <h3 className="ln-price-name">{p.name}</h3>
            <div className="ln-price">
              <span className="ln-price-amount">{p.price}</span>
              {p.period && <span className="ln-price-period">{p.period}</span>}
            </div>
            <p className="ln-price-desc">{p.desc}</p>
            <ul className="ln-price-features">
              {p.features.map((f) => (
                <li key={f}><Icon name="check" size={12} />{f}</li>
              ))}
            </ul>
            <div className="plan-card-radio">
              <div className={`plan-radio ${selected === p.id ? "on" : ""}`}>
                {selected === p.id && <Icon name="check" size={11} />}
              </div>
              <span style={{ fontSize: 13, fontWeight: 500 }}>
                {isEn ? "Choose this plan" : "Choisir cette formule"}
              </span>
            </div>
          </div>
        ))}
      </div>

      <div style={{ maxWidth: 1100, margin: "40px auto 0", textAlign: "center" }}>
        <button
          className="btn primary lg"
          style={{ padding: "14px 36px", fontSize: 15 }}
          onClick={() => nav("/onboarding/policy")}
        >
          {app.t.auth.planContinue} <Icon name="chev-right" size={14} />
        </button>
        <div className="faint" style={{ marginTop: 14, fontSize: 12 }}>
          <Icon name="lock" size={11} style={{ verticalAlign: "middle", marginRight: 4 }} />
          {app.t.auth.planTrial}
        </div>
      </div>
    </div>
  );
}

function ProgStep({ n, label, active, done }: { n: string; label: string; active?: boolean; done?: boolean }) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
      <div
        style={{
          width: 22, height: 22, borderRadius: "50%",
          display: "grid", placeItems: "center",
          fontSize: 11, fontWeight: 600,
          background: done ? "var(--human)" : active ? "var(--human-bg)" : "var(--surface)",
          color: done ? "var(--human-fg)" : active ? "var(--human)" : "var(--text-faint)",
          border: `1px solid ${done || active ? "var(--human)" : "var(--border)"}`,
        }}
      >
        {done ? <Icon name="check" size={11} /> : n}
      </div>
      <span style={{ color: active || done ? "var(--text)" : "var(--text-faint)", fontWeight: active ? 500 : 400 }}>
        {label}
      </span>
    </div>
  );
}