import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { api, ApiError } from "@/lib/api";
import { useApp } from "@/lib/AppContext";
import { useAuthStore, logout, fetchMe } from "@/lib/auth";
import { activeOrgId } from "@/types/api";
import { POLICY_EN, POLICY_FR } from "@/features/onboarding/policy-content";

type Method = "sign" | "code";

interface PolicyStatus {
  organization_id: string;
  current_policy_version: string;
  signed: boolean;
  needs_resign: boolean;
}

export function SecurityPolicy() {
  const app = useApp();
  const isEn = app.lang === "en";
  const nav = useNavigate();
  const [method, setMethod] = useState<Method>("sign");
  const [orgName, setOrgName] = useState("Acme Security Lab");
  const [accepted, setAccepted] = useState(false);
  const [scrolledToEnd, setScrolledToEnd] = useState(false);
  const [codeSent, setCodeSent] = useState(false);
  const [codeDigits, setCodeDigits] = useState<string[]>(["", "", "", "", "", ""]);
  const codeRowRef = useRef<HTMLDivElement>(null);

  function onPolicyScroll(e: React.UIEvent<HTMLDivElement>) {
    const el = e.currentTarget;
    if (el.scrollTop + el.clientHeight >= el.scrollHeight - 30) setScrolledToEnd(true);
  }

  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [sendingCode, setSendingCode] = useState(false);
  const orgId = useAuthStore((s) => activeOrgId(s.me));
  const userEmail = useAuthStore((s) => s.me?.user?.email ?? "");

  const canSubmit =
    !submitting &&
    !!orgId &&
    (method === "sign"
      ? accepted && scrolledToEnd && orgName.trim().length > 2
      : codeDigits.every((d) => d !== ""));

  async function requestCode() {
    if (!orgId || sendingCode) return;
    setSubmitError(null);
    setSendingCode(true);
    try {
      await api(`/orgs/${orgId}/policy/sign/request`, {
        method: "POST",
        body: { locale: app.lang },
      });
      setCodeSent(true);
      setCodeDigits(["", "", "", "", "", ""]);
      // Focus the first OTP digit
      setTimeout(() => {
        const first = codeRowRef.current?.querySelector<HTMLInputElement>("input");
        first?.focus();
      }, 30);
    } catch (e) {
      setSubmitError(e instanceof ApiError ? e.message : (isEn ? "Could not send code" : "Envoi du code impossible"));
    } finally {
      setSendingCode(false);
    }
  }

  async function submit() {
    if (!canSubmit || !orgId) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      if (method === "sign") {
        await api<PolicyStatus>(`/orgs/${orgId}/policy/sign/inline`, {
          method: "POST",
          body: { typed_organization_name: orgName, locale: app.lang },
        });
      } else {
        await api<PolicyStatus>(`/orgs/${orgId}/policy/sign/confirm`, {
          method: "POST",
          body: { code: codeDigits.join("") },
        });
      }
      // Refresh `me` so RequirePolicySigned sees the new signature status —
      // otherwise the tour → /dashboard transition bounces us back to
      // /onboarding/policy because the cached `me.active_organization.policy_signed`
      // is still false.
      await fetchMe();
      nav("/onboarding/tour");
    } catch (e) {
      if (e instanceof ApiError) {
        if (e.status === 401) {
          setSubmitError(isEn ? "Invalid or expired code" : "Code invalide ou expiré");
        } else if (e.status === 403) {
          setSubmitError(isEn ? "Re-authenticate to continue" : "Veuillez vous reconnecter pour continuer");
        } else {
          setSubmitError(e.message);
        }
      } else {
        setSubmitError(isEn ? "Network error" : "Erreur réseau");
      }
    } finally {
      setSubmitting(false);
    }
  }

  async function refuse() {
    await logout();
    nav("/", { replace: true });
  }

  return (
    <div className="sec-policy">
      <div className="sec-topbar">
        <div className="sec-brand" onClick={() => nav("/")}>
          <div className="brand-mark" />
          <div style={{ fontWeight: 600, letterSpacing: "-0.02em", fontSize: 16 }}>
            OSINT<span style={{ color: "var(--ai)" }}>IA</span>
          </div>
        </div>
        <div style={{ display: "flex", gap: 6, marginLeft: "auto" }}>
          <button className="btn sm" onClick={() => app.setLang(app.lang === "fr" ? "en" : "fr")}>
            {app.lang.toUpperCase()}
          </button>
          <button className="btn sm" onClick={app.toggleTheme}>
            <Icon name={app.theme === "dark" ? "sun" : "moon"} size={13} />
          </button>
        </div>
      </div>

      <div className="sec-progress">
        <ProgPip n="1" label={isEn ? "Account" : "Compte"} done />
        <div className="sec-line done" />
        <ProgPip n="2" label={isEn ? "Plan" : "Formule"} done />
        <div className="sec-line done" />
        <ProgPip n="3" label={isEn ? "Security policy" : "Politique de sécurité"} active />
        <div className="sec-line" />
        <ProgPip n="4" label={isEn ? "Onboarding" : "Tour de la plateforme"} />
      </div>

      <div className="sec-inner">
        <div style={{ textAlign: "center", maxWidth: 720, margin: "0 auto 36px" }}>
          <div className="sec-eyebrow">
            <Icon name="shield" size={12} />{" "}
            {isEn ? "Mandatory security charter" : "Charte de sécurité obligatoire"}
          </div>
          <h1 className="sec-title">
            {isEn ? (
              <>One last step.<br /><em>Sign the security policy.</em></>
            ) : (
              <>Un dernier pas.<br /><em>Signez la politique de sécurité.</em></>
            )}
          </h1>
          <p className="sec-sub">
            {isEn
              ? "Because OSINTIA handles passive intelligence on real assets, your organization must commit to using it only on assets you own or are authorized to investigate."
              : "Parce qu'OSINTIA manipule du renseignement passif sur des actifs réels, votre organisation doit s'engager à ne l'utiliser que sur des actifs qu'elle possède ou est autorisée à investiguer."}
          </p>
        </div>

        <div className="sec-method-tabs">
          <button className={`sec-method ${method === "sign" ? "active" : ""}`} onClick={() => setMethod("sign")}>
            <Icon name="key" size={14} />
            <div>
              <div style={{ fontWeight: 500 }}>
                {isEn ? "Sign electronically" : "Signer électroniquement"}
              </div>
              <div className="faint" style={{ fontSize: 11 }}>
                {isEn ? "Read policy + type legal name" : "Lire la charte + saisir le nom légal"}
              </div>
            </div>
          </button>
          <button className={`sec-method ${method === "code" ? "active" : ""}`} onClick={() => setMethod("code")}>
            <Icon name="mail" size={14} />
            <div>
              <div style={{ fontWeight: 500 }}>
                {isEn ? "Confirm by email code" : "Confirmer par code email"}
              </div>
              <div className="faint" style={{ fontSize: 11 }}>
                {isEn ? "6-digit code sent to admin" : "Code 6 chiffres envoyé à l'admin"}
              </div>
            </div>
          </button>
        </div>

        {method === "sign" && (
          <div className="sec-policy-card">
            <div className="sec-policy-doc" onScroll={onPolicyScroll}>
              <h2 className="sec-doc-h">
                {isEn ? "OSINTIA — Acceptable Use & Security Policy" : "OSINTIA — Charte d'usage acceptable & sécurité"}
              </h2>
              <div className="faint" style={{ fontSize: 11, marginBottom: 18 }}>
                {isEn ? "Version 1.0 · Last updated: May 2026" : "Version 1.0 · Dernière mise à jour : mai 2026"}
              </div>

              {(isEn ? POLICY_EN : POLICY_FR).map((sec, i) => (
                <section key={i} style={{ marginBottom: 22 }}>
                  <h3 className="sec-doc-h3">{sec.title}</h3>
                  {sec.paragraphs.map((p, j) => (
                    <p key={j} className="sec-doc-p">{p}</p>
                  ))}
                  {sec.list && (
                    <ul className="sec-doc-ul">
                      {sec.list.map((item, j) => (
                        <li key={j}>{item}</li>
                      ))}
                    </ul>
                  )}
                </section>
              ))}

              <div
                style={{
                  marginTop: 30, paddingTop: 18,
                  borderTop: "1px solid var(--border-subtle)",
                  fontSize: 12, color: "var(--text-faint)",
                }}
              >
                {isEn ? "End of document." : "Fin du document."}
              </div>
            </div>

            <div className="sec-policy-actions">
              {!scrolledToEnd && (
                <div className="sec-scroll-hint">
                  <Icon name="chev-down" size={12} />
                  {isEn ? "Please scroll to the end to enable acceptance" : "Faites défiler jusqu'à la fin pour activer l'acceptation"}
                </div>
              )}

              <label className={`sec-checkbox ${!scrolledToEnd ? "disabled" : ""}`}>
                <input
                  type="checkbox"
                  disabled={!scrolledToEnd}
                  checked={accepted}
                  onChange={(e) => setAccepted(e.target.checked)}
                />
                <span className="sec-check-box">{accepted && <Icon name="check" size={11} />}</span>
                <span style={{ fontSize: 13, lineHeight: 1.5 }}>
                  {isEn ? (
                    <>
                      I have read and accept the OSINTIA Acceptable Use & Security Policy. I confirm that{" "}
                      <b>I represent my organization</b> and have the authority to bind it to these terms.
                    </>
                  ) : (
                    <>
                      J'ai lu et accepte la charte d'usage acceptable OSINTIA. Je confirme{" "}
                      <b>représenter mon organisation</b> et avoir l'autorité pour l'engager.
                    </>
                  )}
                </span>
              </label>

              <div className="field" style={{ marginTop: 14, marginBottom: 0 }}>
                <label>
                  {isEn ? "Type your organization's legal name to sign" : "Saisissez le nom légal de votre organisation pour signer"}
                </label>
                <input
                  className="mono"
                  value={orgName}
                  onChange={(e) => setOrgName(e.target.value)}
                  disabled={!accepted}
                  placeholder="Acme Security Lab SAS"
                />
                <div className="faint" style={{ fontSize: 11, marginTop: 5 }}>
                  {isEn
                    ? "Your signature will be timestamped and stored in your audit log (immutable, hash-chained)."
                    : "Votre signature sera horodatée et stockée dans votre journal d'audit (immuable, chaîne de hash)."}
                </div>
              </div>

              <div style={{ marginTop: 22, display: "flex", gap: 10, alignItems: "center" }}>
                <button
                  className="btn primary lg"
                  style={{ flex: 1, justifyContent: "center", opacity: canSubmit ? 1 : 0.5 }}
                  onClick={submit}
                  disabled={!canSubmit}
                >
                  <Icon name="check" size={13} /> {isEn ? "Sign & continue" : "Signer et continuer"}
                </button>
                <button className="btn" onClick={refuse}>
                  {isEn ? "Refuse & log out" : "Refuser & déconnecter"}
                </button>
              </div>
            </div>
          </div>
        )}

        {method === "code" && (
          <div className="sec-code-card">
            {!codeSent ? (
              <>
                <div className="sec-code-icon"><Icon name="mail" size={20} /></div>
                <h3 style={{ fontSize: 20, fontWeight: 500, fontFamily: "Newsreader, serif", margin: "14px 0 8px" }}>
                  {isEn ? "Send confirmation code" : "Envoyer un code de confirmation"}
                </h3>
                <p className="muted" style={{ fontSize: 13.5, lineHeight: 1.55, maxWidth: 460 }}>
                  {isEn ? (
                    <>
                      A 6-digit code will be sent to <b className="mono">{userEmail || "your email"}</b> — the address
                      registered for your account. The code expires in 10 minutes.
                    </>
                  ) : (
                    <>
                      Un code à 6 chiffres sera envoyé à <b className="mono">{userEmail || "votre email"}</b> —
                      l'adresse enregistrée sur votre compte. Le code expire dans 10 minutes.
                    </>
                  )}
                </p>
                {submitError && (
                  <div className="error" style={{ marginTop: 14, fontSize: 13, color: "var(--danger)" }}>
                    {submitError}
                  </div>
                )}
                <button
                  className="btn primary lg"
                  style={{ marginTop: 22, padding: "12px 28px", opacity: sendingCode ? 0.5 : 1 }}
                  onClick={requestCode}
                  disabled={sendingCode || !orgId}
                >
                  <Icon name="send" size={13} />{" "}
                  {sendingCode
                    ? (isEn ? "Sending..." : "Envoi…")
                    : (isEn ? "Send code" : "Envoyer le code")}
                </button>
              </>
            ) : (
              <>
                <div className="sec-code-icon">
                  <Icon name="check" size={20} style={{ color: "var(--success)" }} />
                </div>
                <h3 style={{ fontSize: 20, fontWeight: 500, fontFamily: "Newsreader, serif", margin: "14px 0 8px" }}>
                  {isEn ? "Code sent" : "Code envoyé"}
                </h3>
                <p className="muted" style={{ fontSize: 13.5, lineHeight: 1.55, maxWidth: 460 }}>
                  {isEn ? (
                    <>Enter the 6-digit code received at <b className="mono">{userEmail}</b>. It expires in 10 minutes.</>
                  ) : (
                    <>Saisissez le code à 6 chiffres reçu à <b className="mono">{userEmail}</b>. Il expire dans 10 minutes.</>
                  )}
                </p>
                <div ref={codeRowRef} style={{ display: "flex", gap: 8, justifyContent: "center", marginTop: 22 }}>
                  {codeDigits.map((d, i) => (
                    <input
                      key={i}
                      maxLength={1}
                      value={d}
                      onChange={(e) => {
                        const v = e.target.value;
                        const next = [...codeDigits];
                        next[i] = v;
                        setCodeDigits(next);
                        if (v && i < 5) {
                          const inputs = codeRowRef.current?.querySelectorAll<HTMLInputElement>("input");
                          inputs?.[i + 1]?.focus();
                        }
                      }}
                      style={{
                        width: 48, height: 56, textAlign: "center", fontSize: 22,
                        fontFamily: "var(--font-mono)", fontWeight: 600,
                        background: "var(--surface)",
                        border: `1px solid ${d !== "" ? "var(--human)" : "var(--border-subtle)"}`,
                        borderRadius: 8, color: "var(--text)", outline: "none",
                      }}
                    />
                  ))}
                </div>
                {submitError && (
                  <div className="error" style={{ marginTop: 14, fontSize: 13, color: "var(--danger)" }}>
                    {submitError}
                  </div>
                )}
                <button
                  className="btn primary lg"
                  style={{ marginTop: 22, padding: "12px 28px", opacity: canSubmit ? 1 : 0.5 }}
                  onClick={submit}
                  disabled={!canSubmit}
                >
                  {isEn ? "Verify & accept" : "Vérifier et accepter"}
                </button>
                <div style={{ marginTop: 12, fontSize: 12 }}>
                  <a
                    style={{ color: "var(--human)", cursor: sendingCode ? "default" : "pointer", opacity: sendingCode ? 0.5 : 1 }}
                    onClick={() => { if (!sendingCode) requestCode(); }}
                  >
                    {sendingCode
                      ? (isEn ? "Sending..." : "Envoi…")
                      : (isEn ? "← Resend code" : "← Renvoyer le code")}
                  </a>
                </div>
              </>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

function ProgPip({ n, label, active, done }: { n: string; label: string; active?: boolean; done?: boolean }) {
  return (
    <div className="sec-pip">
      <div className={`sec-pip-num ${done ? "done" : ""} ${active ? "active" : ""}`}>
        {done ? <Icon name="check" size={11} /> : n}
      </div>
      <span
        style={{
          color: done || active ? "var(--text)" : "var(--text-faint)",
          fontWeight: active ? 500 : 400,
          fontSize: 12.5,
        }}
      >
        {label}
      </span>
    </div>
  );
}