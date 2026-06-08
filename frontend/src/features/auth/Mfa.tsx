import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { useApp } from "@/lib/AppContext";
import { AuthLayout } from "@/features/auth/AuthLayout";
import { fetchMe, useAuthStore, verifyMfa } from "@/lib/auth";
import { clearTourShownThisSession } from "@/lib/onboarding";
import { readStashedInvite } from "@/features/auth/AcceptInvitation";
import { ApiError } from "@/lib/api";

const SLOTS = 6;

export function Mfa() {
  const app = useApp();
  const t = app.t.auth;
  const nav = useNavigate();
  const mfa = useAuthStore((s) => s.mfa);
  const [digits, setDigits] = useState<string[]>(() => Array(SLOTS).fill(""));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inputsRef = useRef<Array<HTMLInputElement | null>>([]);

  // No active MFA challenge → bounce back to login.
  useEffect(() => {
    if (!mfa) nav("/login", { replace: true });
  }, [mfa, nav]);

  useEffect(() => {
    inputsRef.current[0]?.focus();
  }, []);

  function setDigit(i: number, v: string) {
    if (!/^\d?$/.test(v)) return;
    setDigits((d) => {
      const next = [...d];
      next[i] = v;
      return next;
    });
    if (v && i < SLOTS - 1) inputsRef.current[i + 1]?.focus();
  }

  function onKeyDown(i: number, e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Backspace" && !digits[i] && i > 0) {
      inputsRef.current[i - 1]?.focus();
    }
  }

  function onPaste(e: React.ClipboardEvent<HTMLInputElement>) {
    const raw = e.clipboardData.getData("text").replace(/\D/g, "").slice(0, SLOTS);
    if (!raw) return;
    e.preventDefault();
    const next = Array(SLOTS).fill("");
    for (let i = 0; i < raw.length; i++) next[i] = raw[i];
    setDigits(next);
    inputsRef.current[Math.min(raw.length, SLOTS - 1)]?.focus();
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const code = digits.join("");
    if (code.length !== SLOTS) {
      setError(app.lang === "en" ? "Enter all 6 digits." : "Saisissez les 6 chiffres.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await verifyMfa(code);
      // AAL2 reached. Same post-login hydration as the direct path:
      clearTourShownThisSession();
      try { await fetchMe(); } catch { /* best-effort */ }
      nav(readStashedInvite() ? "/accept-invitation" : "/dashboard");
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 401) setError(app.lang === "en" ? "Invalid code." : "Code invalide.");
        else if (err.status === 410) setError(app.lang === "en" ? "Challenge expired. Sign in again." : "Défi expiré. Reconnectez-vous.");
        else setError(err.message);
      } else {
        setError(app.lang === "en" ? "Network error." : "Erreur réseau.");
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
        {t.mfaTitle}
      </h3>
      <p className="muted" style={{ fontSize: 13, marginBottom: 22, marginTop: 6 }}>
        {t.mfaSub} <b className="mono">{maskEmail(mfa?.method === "email" ? "your account" : "your account")}</b>. {t.mfaSubEnd}
      </p>
      <form onSubmit={submit}>
        <div style={{ display: "flex", gap: 8, justifyContent: "center", marginBottom: 22 }}>
          {digits.map((d, i) => (
            <input
              key={i}
              ref={(el) => { inputsRef.current[i] = el; }}
              maxLength={1}
              inputMode="numeric"
              pattern="[0-9]*"
              value={d}
              onChange={(e) => setDigit(i, e.target.value)}
              onKeyDown={(e) => onKeyDown(i, e)}
              onPaste={onPaste}
              style={{
                width: 48, height: 56, textAlign: "center", fontSize: 22,
                fontFamily: "var(--font-mono)", fontWeight: 600,
                background: "var(--surface)",
                border: `1px solid ${d ? "var(--human)" : "var(--border-subtle)"}`,
                borderRadius: 8, color: "var(--text)", outline: "none",
              }}
            />
          ))}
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
          {busy ? "…" : t.mfaVerify}
        </button>
      </form>
      <div style={{ display: "flex", justifyContent: "space-between", marginTop: 14, fontSize: 12 }}>
        <a className="muted" style={{ cursor: "pointer" }} onClick={() => nav("/login")}>
          {t.mfaBack}
        </a>
        <a style={{ color: "var(--human)", cursor: "pointer" }}>{t.mfaResend}</a>
      </div>
      <div
        style={{
          padding: 12, background: "var(--surface)",
          border: "1px solid var(--border-subtle)", borderRadius: 8,
          marginTop: 18, fontSize: 12, color: "var(--text-faint)", lineHeight: 1.5,
        }}
      >
        <Icon name="lock" size={11} style={{ verticalAlign: "middle", marginRight: 4 }} />
        {t.mfaWarn} <a style={{ color: "var(--critical)" }}>{t.mfaWarnEnd}</a>.
      </div>
    </AuthLayout>
  );
}

// Cosmetic email mask. The backend keeps the canonical address, so we don't
// need it here — just want the UI to show something like `l***@acme.com`.
function maskEmail(email: string): string {
  const [user, domain] = email.split("@");
  if (!domain) return email;
  const head = user.length > 0 ? user[0] : "";
  return `${head}***@${domain}`;
}