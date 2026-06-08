// /reset-password?token=… — set a new password with the token from the email.
import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { useApp } from "@/lib/AppContext";
import { api, ApiError } from "@/lib/api";
import { AuthLayout } from "@/features/auth/AuthLayout";

export function ResetPassword() {
  const app = useApp();
  const isEn = app.lang === "en";
  const nav = useNavigate();
  const [params] = useSearchParams();
  const token = params.get("token") || "";

  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const mismatch = confirm.length > 0 && password !== confirm;

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (mismatch) return;
    if (!token) {
      setError(isEn ? "Missing token in the URL." : "Token absent de l'URL.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api("/auth/password/reset/confirm", {
        method: "POST",
        auth: false,
        body: { token, new_password: password },
      });
      setDone(true);
      setTimeout(() => nav("/login", { replace: true }), 3000);
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 401 || err.status === 410) {
          setError(
            isEn
              ? "This reset link is invalid or expired. Request a new one."
              : "Ce lien de réinitialisation est invalide ou expiré. Demandez-en un nouveau.",
          );
        } else if (err.status === 400) {
          // Backend rejected the password (weak / HIBP / length).
          setError(err.message);
        } else {
          setError(err.message);
        }
      } else {
        setError(isEn ? "Network error." : "Erreur réseau.");
      }
    } finally {
      setBusy(false);
    }
  }

  if (done) {
    return (
      <AuthLayout>
        <div
          style={{
            width: 56, height: 56, borderRadius: 14,
            background: "var(--success-bg)", border: "1px solid var(--success)", color: "var(--success)",
            display: "grid", placeItems: "center", marginBottom: 18,
          }}
        >
          <Icon name="check" size={26} />
        </div>
        <h3
          style={{
            fontSize: 22, fontWeight: 500, margin: 0,
            letterSpacing: "-0.015em", fontFamily: "Newsreader, serif",
          }}
        >
          {isEn ? "Password updated." : "Mot de passe mis à jour."}
        </h3>
        <p className="muted" style={{ fontSize: 13.5, marginTop: 8, lineHeight: 1.55 }}>
          {isEn
            ? "You can now sign in with your new password. Redirecting you…"
            : "Vous pouvez maintenant vous connecter avec votre nouveau mot de passe. Redirection…"}
        </p>
        <Link
          to="/login"
          className="btn primary"
          style={{ marginTop: 18, display: "inline-flex", textDecoration: "none" }}
        >
          {isEn ? "Go to sign in" : "Aller à la connexion"} <Icon name="chev-right" size={12} />
        </Link>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout>
      <h3
        style={{
          fontSize: 22, fontWeight: 500, margin: 0,
          letterSpacing: "-0.015em", fontFamily: "Newsreader, serif",
        }}
      >
        {isEn ? "Choose a new password" : "Choisissez un nouveau mot de passe"}
      </h3>
      <p className="muted" style={{ fontSize: 13, marginBottom: 22, marginTop: 6 }}>
        {isEn
          ? "Minimum 12 characters. Checked against HaveIBeenPwned."
          : "12 caractères minimum. Vérifié contre HaveIBeenPwned."}
      </p>
      <form onSubmit={onSubmit}>
        <div className="field">
          <label>{isEn ? "New password" : "Nouveau mot de passe"}</label>
          <input
            type="password"
            autoComplete="new-password"
            required
            minLength={12}
            maxLength={128}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>
        <div className="field">
          <label>{isEn ? "Confirm new password" : "Confirmation"}</label>
          <input
            type="password"
            autoComplete="new-password"
            required
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
          />
          {mismatch && (
            <div style={{ fontSize: 11, color: "var(--critical)", marginTop: 4 }}>
              {isEn ? "Passwords don't match." : "Les mots de passe ne correspondent pas."}
            </div>
          )}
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
          disabled={busy || mismatch || !token}
        >
          {busy ? "…" : isEn ? "Update password" : "Mettre à jour"}
        </button>
      </form>
      <div style={{ textAlign: "center", marginTop: 18, fontSize: 12.5 }} className="muted">
        <Link to="/login" style={{ color: "var(--human)", fontWeight: 500, textDecoration: "none" }}>
          {isEn ? "Back to sign in" : "Retour à la connexion"}
        </Link>
      </div>
    </AuthLayout>
  );
}
