// /accept-invitation?token=… — the user lands here from the invitation email.
//
// Two paths:
//   • Not authenticated → push to /register?invite=<token>. After register +
//     email verify + first sign-in, the SPA will reuse the saved token to
//     POST /invitations/accept automatically (see `useStashedInvite`).
//   • Authenticated     → POST /invitations/accept immediately, show success.
//
// We intentionally never expose the raw invitation token in the address bar
// after consumption — once accepted, the token is dropped from URL + storage.
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { useApp } from "@/lib/AppContext";
import { api, ApiError } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { AuthLayout } from "@/features/auth/AuthLayout";

const INVITE_STORAGE_KEY = "osintia.pendingInvite";

type Status = "loading" | "success" | "missing_token" | "needs_auth" | "invalid" | "expired" | "error";

export function AcceptInvitation() {
  const app = useApp();
  const isEn = app.lang === "en";
  const nav = useNavigate();
  const [params] = useSearchParams();
  const authed = useAuthStore((s) => !!s.accessToken);
  const [status, setStatus] = useState<Status>("loading");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const triggered = useRef(false);

  useEffect(() => {
    if (triggered.current) return;
    const token = params.get("token");
    if (!token) {
      // Maybe we just came back from a successful sign-up and have the token
      // stashed from before.
      const stashed = readStashedInvite();
      if (stashed && authed) {
        triggered.current = true;
        consume(stashed);
        return;
      }
      setStatus("missing_token");
      return;
    }
    if (!authed) {
      // Save token for after register/login.
      stashInvite(token);
      setStatus("needs_auth");
      return;
    }
    triggered.current = true;
    consume(token);

    async function consume(t: string) {
      try {
        await api("/invitations/accept", {
          method: "POST",
          body: { token: t },
        });
        clearStashedInvite();
        setStatus("success");
      } catch (e: unknown) {
        if (e instanceof ApiError) {
          const detail = typeof e.body?.detail === "string" ? e.body.detail : "";
          if (e.status === 410 || /expired/i.test(detail)) {
            setStatus("expired");
          } else if (e.status === 401 || /invalid|used/i.test(detail)) {
            setStatus("invalid");
          } else {
            setStatus("error");
            setErrorMsg(e.message);
          }
        } else {
          setStatus("error");
        }
        clearStashedInvite();
      }
    }
  }, [params, authed]);

  useEffect(() => {
    if (status !== "success") return;
    const t = setTimeout(() => nav("/dashboard", { replace: true }), 2500);
    return () => clearTimeout(t);
  }, [status, nav]);

  return (
    <AuthLayout>
      {status === "loading" && (
        <Block icon="sparkles" tone="ai"
          eyebrow={isEn ? "Joining" : "Connexion à l'organisation"}
          title={isEn ? "Accepting invitation…" : "Acceptation de l'invitation…"}
          body={isEn ? "One moment." : "Un instant."}
        />
      )}

      {status === "needs_auth" && (
        <Block icon="key" tone="ai"
          eyebrow={isEn ? "Sign in to accept" : "Connexion requise"}
          title={
            isEn
              ? <>You've been invited.<br /><em style={{ color: "var(--ai)" }}>Create your account.</em></>
              : <>Vous êtes invité.<br /><em style={{ color: "var(--ai)" }}>Créez votre compte.</em></>
          }
          body={
            isEn
              ? "Once you've created your account and verified your email, you'll be added to the inviting organization automatically."
              : "Une fois votre compte créé et votre email vérifié, vous serez ajouté à l'organisation automatiquement."
          }
        >
          <div style={{ display: "flex", gap: 8, marginTop: 6 }}>
            <Link
              to={`/register?invite=${encodeURIComponent(params.get("token") ?? "")}`}
              className="btn primary"
              style={{ textDecoration: "none" }}
            >
              {isEn ? "Create account" : "Créer mon compte"} <Icon name="chev-right" size={12} />
            </Link>
            <Link to="/login" className="btn" style={{ textDecoration: "none" }}>
              {isEn ? "I already have an account" : "J'ai déjà un compte"}
            </Link>
          </div>
        </Block>
      )}

      {status === "success" && (
        <Block icon="check" tone="success"
          eyebrow={isEn ? "Welcome aboard" : "Bienvenue dans l'équipe"}
          title={isEn ? "You're in." : "C'est fait."}
          body={
            isEn
              ? "Your account is now part of the organization. Redirecting you to the dashboard…"
              : "Votre compte fait maintenant partie de l'organisation. Redirection vers le dashboard…"
          }
          cta={{ label: isEn ? "Go to dashboard" : "Aller au dashboard", href: "/dashboard" }}
        />
      )}

      {status === "expired" && (
        <Block icon="history" tone="warning"
          eyebrow={isEn ? "Invitation expired" : "Invitation expirée"}
          title={isEn ? "This invitation has expired." : "Cette invitation a expiré."}
          body={
            isEn
              ? "Ask an admin of the organization to send a new one."
              : "Demandez à un administrateur de l'organisation de vous en envoyer une nouvelle."
          }
          cta={{ label: isEn ? "Back to home" : "Retour à l'accueil", href: "/" }}
        />
      )}

      {status === "invalid" && (
        <Block icon="x" tone="critical"
          eyebrow={isEn ? "Invalid invitation" : "Invitation invalide"}
          title={isEn ? "This invitation is not valid." : "Cette invitation n'est pas valide."}
          body={
            isEn
              ? "It may have already been used or revoked. Ask the inviter to send a fresh one."
              : "Elle a peut-être déjà été utilisée ou révoquée. Demandez à l'inviteur de la renvoyer."
          }
          cta={{ label: isEn ? "Back to home" : "Retour à l'accueil", href: "/" }}
        />
      )}

      {status === "missing_token" && (
        <Block icon="alert" tone="warning"
          eyebrow={isEn ? "Missing token" : "Token manquant"}
          title={isEn ? "No invitation token in the URL." : "Aucun token d'invitation dans l'URL."}
          body={
            isEn
              ? "Open the link from your invitation email, or paste the full URL."
              : "Ouvrez le lien depuis votre email d'invitation, ou collez l'URL complète."
          }
          cta={{ label: isEn ? "Back to home" : "Retour à l'accueil", href: "/" }}
        />
      )}

      {status === "error" && (
        <Block icon="alert" tone="critical"
          eyebrow={isEn ? "Something went wrong" : "Une erreur est survenue"}
          title={isEn ? "We couldn't accept the invitation." : "Impossible d'accepter l'invitation."}
          body={
            errorMsg ||
            (isEn ? "Try again in a minute, or contact support." : "Réessayez dans une minute ou contactez le support.")
          }
          cta={{ label: isEn ? "Back to home" : "Retour à l'accueil", href: "/" }}
        />
      )}
    </AuthLayout>
  );
}

// -------- Stashed-invite helpers --------------------------------------------
// We use localStorage (not sessionStorage) because the email-verification
// link often opens in a NEW tab, which would wipe sessionStorage and orphan
// the invite. localStorage survives the cross-tab bounce.
//
// Security guardrails:
//   - 7-day TTL (same as the server-side invite TTL by default). Expired
//     entries are dropped on read.
//   - We clear the entry as soon as the invite is accepted OR rejected,
//     so the bearer-equivalent token never lingers post-use.
//
// We also write to sessionStorage as a redundant copy for users that DO
// stay in one tab — that way nothing changes for them.

const INVITE_TTL_MS = 7 * 24 * 60 * 60 * 1000;

interface StashedInvite {
  token: string;
  storedAt: number;
}

function stashInvite(token: string): void {
  const payload: StashedInvite = { token, storedAt: Date.now() };
  const serialized = JSON.stringify(payload);
  try { localStorage.setItem(INVITE_STORAGE_KEY, serialized); } catch { /* private mode */ }
  try { sessionStorage.setItem(INVITE_STORAGE_KEY, serialized); } catch { /* idem */ }
}

export function readStashedInvite(): string | null {
  for (const store of [localStorage, sessionStorage]) {
    try {
      const raw = store.getItem(INVITE_STORAGE_KEY);
      if (!raw) continue;
      // Backward compat: older versions stored the raw token directly.
      if (!raw.startsWith("{")) return raw;
      const parsed = JSON.parse(raw) as StashedInvite;
      if (!parsed.token) continue;
      if (Date.now() - parsed.storedAt > INVITE_TTL_MS) {
        // Expired — drop and keep looking (the other store may have fresher data).
        try { store.removeItem(INVITE_STORAGE_KEY); } catch { /* ignore */ }
        continue;
      }
      return parsed.token;
    } catch { /* JSON parse / SecurityError — try next store */ }
  }
  return null;
}

export function clearStashedInvite(): void {
  try { localStorage.removeItem(INVITE_STORAGE_KEY); } catch { /* ignore */ }
  try { sessionStorage.removeItem(INVITE_STORAGE_KEY); } catch { /* ignore */ }
}

// -------- Block (visual primitive shared with VerifyEmail) -----------------
interface BlockProps {
  icon: "sparkles" | "check" | "history" | "x" | "alert" | "key";
  tone: "ai" | "success" | "warning" | "critical";
  eyebrow: string;
  title: React.ReactNode;
  body: React.ReactNode;
  cta?: { label: string; href: string };
  children?: React.ReactNode;
}

function Block({ icon, tone, eyebrow, title, body, cta, children }: BlockProps) {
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
      {children}
    </>
  );
}
