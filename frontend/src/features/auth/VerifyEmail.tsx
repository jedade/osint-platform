// /verify-email — consumes the token from the email link.
//
// Why the SPA owns this UX (vs. the backend serving its own page):
//   1. We control the look — same brand, dark/light theme, FR/EN.
//   2. We can show actionable next steps (sign in CTA) inside the same shell.
//   3. The link in the email points to the SPA, so email-client link
//      prefetchers (Gmail, Outlook, Apple Mail) don't burn the token before
//      the human clicks — we only call the API on real mount.
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { useApp } from "@/lib/AppContext";
import { api, ApiError } from "@/lib/api";
import { AuthLayout } from "@/features/auth/AuthLayout";

type Status = "loading" | "success" | "invalid" | "expired" | "error";

export function VerifyEmail() {
  const app = useApp();
  const isEn = app.lang === "en";
  const nav = useNavigate();
  const [params] = useSearchParams();
  const [status, setStatus] = useState<Status>("loading");
  const [serverMsg, setServerMsg] = useState<string | null>(null);
  const triggered = useRef(false);

  useEffect(() => {
    if (triggered.current) return;
    triggered.current = true;
    const token = params.get("token");
    if (!token) {
      setStatus("invalid");
      return;
    }
    const q = new URLSearchParams({ token, lang: app.lang });
    api<{ message: string }>(`/auth/verify-email?${q.toString()}`, { auth: false })
      .then((r) => {
        setStatus("success");
        setServerMsg(r.message ?? null);
      })
      .catch((e: unknown) => {
        if (e instanceof ApiError) {
          const detail = typeof e.body?.detail === "string" ? e.body.detail : "";
          if (e.status === 410 || /expired/i.test(detail)) {
            setStatus("expired");
          } else if (e.status === 401 || /invalid|used/i.test(detail)) {
            setStatus("invalid");
          } else {
            setStatus("error");
            setServerMsg(e.message);
          }
        } else {
          setStatus("error");
        }
      });
  }, [params, app.lang]);

  // Auto-redirect to /login 4 s after a successful verification so users who
  // came in from the email aren't stranded reading the green tick.
  useEffect(() => {
    if (status !== "success") return;
    const t = setTimeout(() => nav("/login", { replace: true }), 4000);
    return () => clearTimeout(t);
  }, [status, nav]);

  return (
    <AuthLayout>
      {status === "loading" && (
        <Block
          icon="sparkles"
          tone="ai"
          eyebrow={isEn ? "Verifying" : "Vérification"}
          title={isEn ? "Confirming your email…" : "Confirmation de votre email…"}
          body={
            isEn
              ? "Hold on a moment — we're activating your account."
              : "Un instant — nous activons votre compte."
          }
        />
      )}

      {status === "success" && (
        <Block
          icon="check"
          tone="success"
          eyebrow={isEn ? "Account activated" : "Compte activé"}
          title={
            isEn ? (
              <>You're in.<br /><em style={{ color: "var(--ai)" }}>Welcome to OSINTIA.</em></>
            ) : (
              <>C'est fait.<br /><em style={{ color: "var(--ai)" }}>Bienvenue dans OSINTIA.</em></>
            )
          }
          body={
            serverMsg ||
            (isEn
              ? "Your email is verified. Redirecting you to the sign-in screen…"
              : "Votre email est vérifié. Redirection vers la page de connexion…")
          }
          cta={{
            label: isEn ? "Go to sign in" : "Aller à la connexion",
            href: "/login",
          }}
        />
      )}

      {status === "expired" && (
        <Block
          icon="history"
          tone="warning"
          eyebrow={isEn ? "Link expired" : "Lien expiré"}
          title={
            isEn
              ? "This activation link has expired."
              : "Ce lien d'activation a expiré."
          }
          body={
            isEn
              ? "Verification links are valid for 24 hours. Sign in to receive a fresh link."
              : "Les liens de vérification sont valides 24 heures. Connectez-vous pour en recevoir un nouveau."
          }
          cta={{
            label: isEn ? "Sign in to resend" : "Se connecter pour renvoyer",
            href: "/login",
          }}
        />
      )}

      {status === "invalid" && (
        <Block
          icon="x"
          tone="critical"
          eyebrow={isEn ? "Invalid link" : "Lien invalide"}
          title={
            isEn
              ? "This activation link is not valid."
              : "Ce lien d'activation n'est pas valide."
          }
          body={
            isEn
              ? "It may have already been used, or it was truncated by your email client. Try copying the full URL from your email."
              : "Il a peut-être déjà été utilisé, ou tronqué par votre client mail. Essayez de copier l'URL complète depuis votre email."
          }
          cta={{ label: isEn ? "Back to sign in" : "Retour à la connexion", href: "/login" }}
        />
      )}

      {status === "error" && (
        <Block
          icon="alert"
          tone="critical"
          eyebrow={isEn ? "Something went wrong" : "Une erreur est survenue"}
          title={isEn ? "We couldn't activate your account." : "Activation impossible."}
          body={
            serverMsg ||
            (isEn
              ? "Please try again in a minute. If the issue persists, contact support."
              : "Réessayez dans une minute. Si le problème persiste, contactez le support.")
          }
          cta={{ label: isEn ? "Back to sign in" : "Retour à la connexion", href: "/login" }}
        />
      )}
    </AuthLayout>
  );
}

interface BlockProps {
  icon: "sparkles" | "check" | "history" | "x" | "alert";
  tone: "ai" | "success" | "warning" | "critical";
  eyebrow: string;
  title: React.ReactNode;
  body: React.ReactNode;
  cta?: { label: string; href: string };
}

function Block({ icon, tone, eyebrow, title, body, cta }: BlockProps) {
  const toneVars: Record<BlockProps["tone"], { bg: string; border: string; color: string }> = {
    ai:       { bg: "var(--ai-bg)", border: "var(--ai-border)", color: "var(--ai)" },
    success:  { bg: "var(--success-bg)", border: "var(--success)", color: "var(--success)" },
    warning:  { bg: "var(--warning-bg)", border: "var(--warning)", color: "var(--warning)" },
    critical: { bg: "var(--critical-bg)", border: "var(--critical)", color: "var(--critical)" },
  };
  const v = toneVars[tone];

  return (
    <>
      <div
        style={{
          width: 56, height: 56, borderRadius: 14,
          background: v.bg, border: `1px solid ${v.border}`, color: v.color,
          display: "grid", placeItems: "center", marginBottom: 18,
        }}
      >
        <Icon name={icon} size={26} />
      </div>
      <div
        style={{
          fontFamily: "Newsreader, Georgia, serif", fontSize: 11, fontWeight: 600,
          letterSpacing: "0.1em", textTransform: "uppercase",
          color: v.color, marginBottom: 10,
        }}
      >
        {eyebrow}
      </div>
      <h1
        style={{
          fontFamily: "Newsreader, Georgia, serif", fontSize: 28, fontWeight: 400,
          letterSpacing: "-0.02em", lineHeight: 1.2, margin: "0 0 14px",
        }}
      >
        {title}
      </h1>
      <p className="muted" style={{ fontSize: 14.5, lineHeight: 1.6, margin: "0 0 22px" }}>
        {body}
      </p>
      {cta && (
        <Link
          to={cta.href}
          className="btn primary"
          style={{ display: "inline-flex", textDecoration: "none" }}
        >
          {cta.label} <Icon name="chev-right" size={12} />
        </Link>
      )}
    </>
  );
}
