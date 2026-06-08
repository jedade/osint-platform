import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useApp } from "@/lib/AppContext";
import { AuthLayout } from "@/features/auth/AuthLayout";
import { fetchMe, login } from "@/lib/auth";
import { clearTourShownThisSession } from "@/lib/onboarding";
import { readStashedInvite } from "@/features/auth/AcceptInvitation";
import { ApiError } from "@/lib/api";

export function Login() {
  const app = useApp();
  const t = app.t.auth;
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const r = await login({ email, password });
      if ("mfa_required" in r && r.mfa_required) {
        nav("/mfa");
      } else {
        // AAL1 direct (MFA not enforced for this user). Hydrate profile so
        // chrome (sidebar avatar, role badge) renders correctly. Reset the
        // session flag so the dashboard tour pops once on this login.
        clearTourShownThisSession();
        try { await fetchMe(); } catch { /* best-effort */ }
        // If we came in here from an invitation email, consume the stashed
        // token before landing on the dashboard.
        nav(readStashedInvite() ? "/accept-invitation" : "/dashboard");
      }
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 401) setError(app.lang === "en" ? "Invalid email or password." : "Email ou mot de passe invalide.");
        else if (err.status === 429) setError(app.lang === "en" ? "Too many attempts. Try again later." : "Trop de tentatives. Réessayez plus tard.");
        else setError(err.message);
      } else {
        setError(app.lang === "en" ? "Network error. Try again." : "Erreur réseau. Réessayez.");
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthLayout>
      <h3
        style={{
          fontSize: 22, margin: 0, letterSpacing: "-0.015em",
          fontFamily: "Newsreader, serif", fontWeight: 500,
        }}
      >
        {t.signInTitle}
      </h3>
      <p className="muted" style={{ fontSize: 13, marginBottom: 22, marginTop: 6 }}>{t.signInSub}</p>
      <form onSubmit={onSubmit}>
        <div className="field">
          <label>{t.email}</label>
          <input
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </div>
        <div className="field">
          <label style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span>{t.password}</span>
            <Link
              to="/forgot-password"
              style={{ fontSize: 11, color: "var(--human)", fontWeight: 400, textDecoration: "none" }}
            >
              {t.forgot}
            </Link>
          </label>
          <input
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>
        {error && (
          <div
            style={{
              background: "var(--critical-bg)", color: "var(--critical)",
              border: "1px solid var(--critical)", borderRadius: 8,
              padding: "8px 12px", fontSize: 12, marginBottom: 12,
            }}
          >
            {error}
          </div>
        )}
        <button
          type="submit"
          className="btn primary lg"
          style={{ width: "100%", justifyContent: "center" }}
          disabled={busy}
        >
          {busy ? "…" : t.signIn}
        </button>
      </form>
      <div
        style={{
          display: "grid", gridTemplateColumns: "1fr auto 1fr",
          alignItems: "center", gap: 10, margin: "20px 0",
        }}
      >
        <div style={{ height: 1, background: "var(--border-subtle)" }} />
        <span className="faint" style={{ fontSize: 11 }}>{t.or}</span>
        <div style={{ height: 1, background: "var(--border-subtle)" }} />
      </div>
      <div style={{ display: "grid", gap: 8 }}>
        <button type="button" className="btn" style={{ justifyContent: "center" }}>{t.withGoogle}</button>
        <button type="button" className="btn" style={{ justifyContent: "center" }}>{t.withMicrosoft}</button>
        <button type="button" className="btn" style={{ justifyContent: "center" }}>{t.withGithub}</button>
      </div>
      <div style={{ textAlign: "center", marginTop: 20, fontSize: 12.5 }} className="muted">
        {t.noAccount}{" "}
        <Link to="/register" style={{ color: "var(--human)", fontWeight: 500, textDecoration: "none" }}>
          {t.createOrg}
        </Link>
      </div>
    </AuthLayout>
  );
}