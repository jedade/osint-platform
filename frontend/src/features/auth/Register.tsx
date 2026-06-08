import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useApp } from "@/lib/AppContext";
import { AuthLayout } from "@/features/auth/AuthLayout";
import { register } from "@/lib/auth";
import { ApiError } from "@/lib/api";

const INVITE_STORAGE_KEY = "osintia.pendingInvite";

export function Register() {
  const app = useApp();
  const t = app.t.auth;
  const nav = useNavigate();
  const [params] = useSearchParams();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [orgName, setOrgName] = useState("");
  const [password, setPassword] = useState("");

  // If we arrived here from an invitation email (link points at
  // /accept-invitation which then routes to /register?invite=<token>),
  // stash the token in sessionStorage. Login.tsx / Mfa.tsx pick it up
  // post-auth and redirect to /accept-invitation to consume it.
  // We do this once on mount so even if the user re-types the URL the
  // session keeps the invite alive across the verify-email → login bounce.
  const inviteToken = params.get("invite");
  useEffect(() => {
    if (!inviteToken) return;
    // Mirror AcceptInvitation.tsx storage shape so readStashedInvite() picks
    // it up no matter which store survives the verify-email round-trip.
    const payload = JSON.stringify({ token: inviteToken, storedAt: Date.now() });
    try { localStorage.setItem(INVITE_STORAGE_KEY, payload); } catch { /* private mode */ }
    try { sessionStorage.setItem(INVITE_STORAGE_KEY, payload); } catch { /* idem */ }
  }, [inviteToken]);
  // Honeypot — DO NOT touch from UI code. The field is rendered off-screen,
  // with autocomplete=off, aria-hidden, and tabindex=-1 so screen readers and
  // password managers ignore it. Naive bots iterating over <input> children
  // fill every text field they see — we send whatever they wrote to the
  // backend, which returns a 201 fake on hit (silent rejection).
  const [companyUrl, setCompanyUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await register({
        full_name: fullName,
        email,
        password,
        organization_name: orgName || undefined,
        company_url: companyUrl || undefined,  // honeypot — should be ""
      });
      // After register the backend sends a verification email — no token is
      // issued yet, so we proceed to plan selection. The dashboard route gates
      // on the auth store + Me to send unverified users back here if needed.
      nav("/onboarding/plan");
    } catch (err) {
      if (err instanceof ApiError) {
        const code = err.body?.error_code;
        const detail = typeof err.body?.detail === "string" ? err.body.detail : "";
        if (err.status === 409) {
          setError(app.lang === "en" ? "Email already registered." : "Email déjà enregistré.");
        } else if (code === "DISPOSABLE_EMAIL_REJECTED" || /disposable/i.test(detail)) {
          setError(
            app.lang === "en"
              ? "Please use a work email — disposable addresses aren't accepted."
              : "Utilisez un email professionnel — les adresses jetables ne sont pas acceptées.",
          );
        } else if (/no.*MX|not deliverable|email not deliverable/i.test(detail)) {
          setError(
            app.lang === "en"
              ? "This email domain doesn't accept mail. Check for typos."
              : "Ce domaine email n'accepte pas le courrier. Vérifiez la saisie.",
          );
        } else if (err.status === 400) {
          setError(err.message);
        } else if (err.status === 429) {
          setError(app.lang === "en" ? "Too many sign-ups from your network." : "Trop d'inscriptions depuis votre réseau.");
        } else {
          setError(err.message);
        }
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
          fontSize: 22, fontWeight: 500, margin: 0,
          letterSpacing: "-0.015em", fontFamily: "Newsreader, serif",
        }}
      >
        {t.registerTitle}
      </h3>
      <p className="muted" style={{ fontSize: 13, marginBottom: 22, marginTop: 6 }}>{t.registerSub}</p>
      {inviteToken && (
        <div
          style={{
            padding: "10px 12px",
            marginBottom: 18,
            borderRadius: 8,
            background: "var(--ai-bg)",
            border: "1px solid var(--ai-border)",
            fontSize: 12.5,
            lineHeight: 1.5,
          }}
        >
          {app.lang === "en"
            ? "Creating your account to accept an organization invitation — you'll be added automatically after verifying your email."
            : "Vous créez votre compte pour accepter une invitation — vous serez ajouté(e) à l'organisation après la vérification de votre email."}
        </div>
      )}
      <form onSubmit={onSubmit}>
        <div className="field">
          <label>{t.fullName}</label>
          <input required value={fullName} onChange={(e) => setFullName(e.target.value)} autoComplete="name" />
        </div>
        <div className="field">
          <label>{t.email}</label>
          <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" />
        </div>
        {/* Hide the org-name field when the user is joining via invitation —
            they'll inherit the inviting org, no personal org needed. */}
        {!inviteToken && (
          <div className="field">
            <label>{t.orgName}</label>
            <input value={orgName} onChange={(e) => setOrgName(e.target.value)} autoComplete="organization" />
          </div>
        )}
        <div className="field">
          <label>
            {t.password} ({app.lang === "en" ? "12 chars min." : "12 caractères min."})
          </label>
          <input
            type="password"
            required
            minLength={12}
            maxLength={128}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="new-password"
          />
        </div>
        <div style={{ fontSize: 11, color: "var(--text-faint)", marginBottom: 16, lineHeight: 1.5 }}>
          {t.pwHelp}
        </div>

        {/* Honeypot — invisible to humans, irresistible to naive bots.
            DO NOT remove the aria-hidden/tabindex/autocomplete attributes. */}
        <div
          aria-hidden="true"
          style={{
            position: "absolute", left: "-9999px", top: "auto",
            width: 1, height: 1, overflow: "hidden",
          }}
        >
          <label htmlFor="company_url">Company URL (do not fill)</label>
          <input
            id="company_url"
            name="company_url"
            type="text"
            tabIndex={-1}
            autoComplete="off"
            value={companyUrl}
            onChange={(e) => setCompanyUrl(e.target.value)}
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
          {busy ? "…" : t.createAccount}
        </button>
      </form>
      <div style={{ textAlign: "center", marginTop: 16, fontSize: 12.5 }} className="muted">
        {t.already}{" "}
        <Link to="/login" style={{ color: "var(--human)", fontWeight: 500, textDecoration: "none" }}>
          {t.signInLink}
        </Link>
      </div>
    </AuthLayout>
  );
}