// Shared brand-panel layout for /login, /register, /mfa. The auth-service
// returns AAL2-required responses on login so we route through the right step
// based on store state, not a parent prop.
import type { ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { Pill } from "@/components/UI";
import { useApp } from "@/lib/AppContext";

export function AuthLayout({ children }: { children: ReactNode }) {
  const app = useApp();
  const nav = useNavigate();
  const t = app.t.auth;

  return (
    <div style={{ minHeight: "100vh", display: "grid", placeItems: "center", padding: 40, background: "var(--bg)" }}>
      <div style={{ position: "fixed", top: 20, left: 24, zIndex: 10, display: "flex", gap: 8 }}>
        <button className="btn sm" onClick={() => nav("/")}>
          <Icon name="chev-right" size={11} style={{ transform: "rotate(180deg)" }} />
          {app.lang === "en" ? "Back to home" : "Retour à l'accueil"}
        </button>
      </div>
      <div
        style={{
          position: "fixed", top: 20, right: 24, zIndex: 10,
          display: "flex", gap: 6, alignItems: "center",
        }}
      >
        <button className="btn sm" onClick={() => app.setLang(app.lang === "fr" ? "en" : "fr")}>
          {app.lang.toUpperCase()}
        </button>
        <button className="btn sm" onClick={app.toggleTheme}>
          <Icon name={app.theme === "dark" ? "sun" : "moon"} size={13} />
        </button>
      </div>

      <div
        style={{
          width: "100%", maxWidth: 980,
          display: "grid", gridTemplateColumns: "1fr 1fr",
          borderRadius: 16, overflow: "hidden",
          border: "1px solid var(--border-subtle)", background: "var(--bg-elev)",
          boxShadow: "var(--shadow-lg)",
        }}
      >
        <div className="auth-brand">
          <div style={{ display: "flex", alignItems: "center", gap: 10, cursor: "pointer" }} onClick={() => nav("/")}>
            <div className="brand-mark" />
            <div style={{ fontWeight: 600, letterSpacing: "-0.02em", fontSize: 16 }}>
              OSINT<span style={{ color: "var(--ai)" }}>IA</span>
            </div>
          </div>
          <div style={{ flex: 1, display: "flex", flexDirection: "column", justifyContent: "center", gap: 16 }}>
            <h2
              style={{
                fontFamily: "Newsreader, serif",
                fontSize: 36, fontWeight: 400, margin: 0,
                lineHeight: 1.1, letterSpacing: "-0.02em",
              }}
            >
              {t.brand1}<br />
              <em style={{ fontStyle: "italic", color: "var(--ai)" }}>{t.brand2}</em>
            </h2>
            <p style={{ opacity: 0.75, fontSize: 14, margin: 0, lineHeight: 1.6 }}>{t.brandSub}</p>
            <div style={{ display: "flex", gap: 8, marginTop: 12, flexWrap: "wrap" }}>
              <Pill variant="ai" dot>AAL2 · NIST 800-63B</Pill>
              <Pill variant="default" dot>ASVS L2</Pill>
            </div>
          </div>
          <div style={{ fontSize: 11, opacity: 0.5 }}>
            © 2026 OSINTIA · {app.lang === "en" ? "Passive sources only" : "Sources passives uniquement"}
          </div>
        </div>

        <div style={{ padding: 40 }}>{children}</div>
      </div>
    </div>
  );
}