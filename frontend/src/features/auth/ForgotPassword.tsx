// /forgot-password — initiate a password reset.
// We ALWAYS show the success screen regardless of whether the email exists
// (the backend mirrors this). This avoids leaking which addresses are
// registered (account-enumeration anti-pattern, OWASP ASVS V2.5.1).
import { useState } from "react";
import { Link } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { useApp } from "@/lib/AppContext";
import { api, ApiError } from "@/lib/api";
import { AuthLayout } from "@/features/auth/AuthLayout";

export function ForgotPassword() {
  const app = useApp();
  const isEn = app.lang === "en";
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api("/auth/password/reset/request", {
        method: "POST",
        auth: false,
        body: { email },
      });
      setSent(true);
    } catch (err) {
      if (err instanceof ApiError && err.status === 429) {
        setError(
          isEn
            ? "Too many requests. Please try again in an hour."
            : "Trop de demandes. Réessayez dans une heure.",
        );
      } else {
        // Even on transport error, behave as if it worked (anti-enumeration).
        setSent(true);
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthLayout>
      {!sent ? (
        <>
          <h3
            style={{
              fontSize: 22, fontWeight: 500, margin: 0,
              letterSpacing: "-0.015em", fontFamily: "Newsreader, serif",
            }}
          >
            {isEn ? "Forgot your password?" : "Mot de passe oublié ?"}
          </h3>
          <p className="muted" style={{ fontSize: 13, marginBottom: 22, marginTop: 6 }}>
            {isEn
              ? "Enter your work email and we'll send a reset link valid for 1 hour."
              : "Saisissez votre email professionnel et nous enverrons un lien de réinitialisation valide 1 heure."}
          </p>
          <form onSubmit={onSubmit}>
            <div className="field">
              <label>{isEn ? "Work email" : "Email professionnel"}</label>
              <input
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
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
              {busy ? "…" : isEn ? "Send reset link" : "Envoyer le lien"}
            </button>
          </form>
          <div style={{ textAlign: "center", marginTop: 18, fontSize: 12.5 }} className="muted">
            {isEn ? "Remembered it?" : "Vous vous en souvenez ?"}{" "}
            <Link to="/login" style={{ color: "var(--human)", fontWeight: 500, textDecoration: "none" }}>
              {isEn ? "Sign in" : "Se connecter"}
            </Link>
          </div>
        </>
      ) : (
        <>
          <div
            style={{
              width: 56, height: 56, borderRadius: 14,
              background: "var(--ai-bg)", border: "1px solid var(--ai-border)", color: "var(--ai)",
              display: "grid", placeItems: "center", marginBottom: 18,
            }}
          >
            <Icon name="mail" size={26} />
          </div>
          <h3
            style={{
              fontSize: 22, fontWeight: 500, margin: 0,
              letterSpacing: "-0.015em", fontFamily: "Newsreader, serif",
            }}
          >
            {isEn ? "Check your inbox." : "Vérifiez votre boîte mail."}
          </h3>
          <p className="muted" style={{ fontSize: 13.5, marginTop: 8, lineHeight: 1.55 }}>
            {isEn ? (
              <>
                If an account exists for <b className="mono">{email}</b>, we sent a reset link.
                The link is valid for <b>1 hour</b>. Don't forget to check spam.
              </>
            ) : (
              <>
                Si un compte existe pour <b className="mono">{email}</b>, nous avons envoyé un lien de réinitialisation.
                Le lien est valide <b>1 heure</b>. Pensez à vérifier les spams.
              </>
            )}
          </p>
          <Link
            to="/login"
            className="btn"
            style={{ marginTop: 20, display: "inline-flex", textDecoration: "none" }}
          >
            <Icon name="chev-right" size={12} style={{ transform: "rotate(180deg)" }} />
            {isEn ? "Back to sign in" : "Retour à la connexion"}
          </Link>
        </>
      )}
    </AuthLayout>
  );
}
