// Org settings — wired to real iam-service endpoints where a backend exists:
//   General   → GET/PATCH /orgs/{id}
//   Audit     → GET /orgs/{id}/audit (paginated)
//   Compliance→ GET /orgs/{id}/policy/status + the policy signing UI is on
//               /onboarding/policy
// "Coming soon" tabs (API keys, Webhooks, Billing) have no backend yet; they
// are kept in the nav so the design is intact but render a placeholder.
import { useCallback, useEffect, useState } from "react";
import { Icon } from "@/components/Icon";
import { Card, Pill } from "@/components/UI";
import { api, ApiError } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { activeOrgId } from "@/types/api";

type Tab = "account" | "general" | "api" | "webhooks" | "billing" | "audit" | "compliance";

interface OrgDTO {
  id: string;
  name: string;
  slug: string;
  legal_name: string | null;
  type: string;
  industry: string | null;
  size: string | null;
  country: string | null;
  legal_identifier: string | null;
  vat_number: string | null;
  address_line1: string | null;
  city: string | null;
  postal_code: string | null;
  website: string | null;
  description: string | null;
  plan: string;
  data_region: string | null;
  requires_mfa: boolean;
}

interface AuditEntry {
  id: number;
  organization_id: string | null;
  actor_user_id: string | null;
  actor_type: string;
  action: string;
  target_type: string | null;
  target_id: string | null;
  metadata: Record<string, unknown>;
  ip_address: string | null;
  severity: string;
  created_at: string;
}

interface PageResp<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

interface PolicyStatus {
  organization_id: string;
  current_policy_version: string;
  signed: boolean;
  signed_at: string | null;
  signed_version: string | null;
  signed_locale: string | null;
  signed_via: "code" | "signature" | null;
  signed_by_user_id: string | null;
  needs_resign: boolean;
}

export function Settings() {
  const [tab, setTab] = useState<Tab>("account");
  const orgId = useAuthStore((s) => activeOrgId(s.me));

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Paramètres</h1>
          <div className="page-subtitle">Compte personnel et organisation</div>
        </div>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "220px 1fr", gap: 24 }}>
        <nav style={{ display: "flex", flexDirection: "column", gap: 2 }}>
          <div
            className="faint"
            style={{
              fontSize: 10.5, fontWeight: 600, padding: "8px 10px",
              textTransform: "uppercase", letterSpacing: "0.07em",
            }}
          >
            Mon compte
          </div>
          <div className={`nav-item ${tab === "account" ? "active" : ""}`} onClick={() => setTab("account")}>
            Profil &amp; sécurité
          </div>
          {orgId && (
            <>
              <div
                className="faint"
                style={{
                  fontSize: 10.5, fontWeight: 600, padding: "14px 10px 6px",
                  textTransform: "uppercase", letterSpacing: "0.07em",
                }}
              >
                Organisation
              </div>
              {[
                { id: "general" as const, label: "Général" },
                { id: "audit" as const, label: "Audit logs" },
                { id: "compliance" as const, label: "Conformité" },
                { id: "api" as const, label: "Clés API" },
                { id: "webhooks" as const, label: "Webhooks" },
                { id: "billing" as const, label: "Facturation & quotas" },
              ].map((t) => (
                <div
                  key={t.id}
                  className={`nav-item ${tab === t.id ? "active" : ""}`}
                  onClick={() => setTab(t.id)}
                >
                  {t.label}
                </div>
              ))}
            </>
          )}
        </nav>

        <div>
          {tab === "account" && <AccountTab />}
          {tab === "general" && orgId && <GeneralTab orgId={orgId} />}
          {tab === "audit" && orgId && <AuditTab orgId={orgId} />}
          {tab === "compliance" && orgId && <ComplianceTab orgId={orgId} />}
          {(tab === "api" || tab === "webhooks" || tab === "billing") && <ComingSoon tab={tab} />}
        </div>
      </div>
    </div>
  );
}

// ---------- Account tab (user profile) ----------
function AccountTab() {
  const me = useAuthStore((s) => s.me);
  const setMe = useAuthStore((s) => s.setMe);
  const [fullName, setFullName] = useState(me?.user.full_name ?? "");
  const [phone, setPhone] = useState(me?.user.phone ?? "");
  const [locale, setLocale] = useState(me?.user.locale ?? "fr");
  const [timezone, setTimezone] = useState(me?.user.timezone ?? "UTC");
  const [saving, setSaving] = useState(false);
  const [savedAt, setSavedAt] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Keep local fields in sync if me is refreshed elsewhere.
  useEffect(() => {
    if (!me) return;
    setFullName(me.user.full_name ?? "");
    setPhone(me.user.phone ?? "");
    setLocale(me.user.locale ?? "fr");
    setTimezone(me.user.timezone ?? "UTC");
  }, [me]);

  async function save() {
    setSaving(true);
    setError(null);
    try {
      const updated = await api<{
        id: string;
        email: string;
        full_name: string;
        avatar_url: string | null;
        phone: string | null;
        locale: string;
        timezone: string;
        last_active_at: string | null;
      }>("/users/me", {
        method: "PATCH",
        body: { full_name: fullName, phone: phone || null, locale, timezone },
      });
      if (me) {
        setMe({
          ...me,
          user: { ...me.user, ...updated },
        });
      }
      setSavedAt(Date.now());
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Erreur réseau");
    } finally {
      setSaving(false);
    }
  }

  if (!me) {
    return (
      <Card title="Profil">
        <div style={{ padding: 22 }}>Chargement…</div>
      </Card>
    );
  }

  return (
    <>
      <Card title="Profil" subtitle="Informations personnelles">
        <div style={{ padding: 22, maxWidth: 540 }}>
          <Field label="Nom complet" value={fullName} onChange={setFullName} />
          <div className="field">
            <label>Email</label>
            <input value={me.user.email} disabled style={{ opacity: 0.6 }} />
            <div className="faint" style={{ fontSize: 11, marginTop: 4 }}>
              Pour changer d'email, contactez le support.
            </div>
          </div>
          <Field label="Téléphone" value={phone} onChange={setPhone} />
          <div className="field">
            <label>Langue</label>
            <select value={locale} onChange={(e) => setLocale(e.target.value)}>
              <option value="fr">Français</option>
              <option value="en">English</option>
            </select>
          </div>
          <Field label="Fuseau horaire" value={timezone} onChange={setTimezone} />
          {error && <div style={{ color: "#b91c1c", marginBottom: 12, fontSize: 13 }}>{error}</div>}
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <button className="btn primary" onClick={save} disabled={saving}>
              {saving ? "Enregistrement…" : "Enregistrer"}
            </button>
            {savedAt && !saving && <span className="faint" style={{ fontSize: 12 }}>✓ enregistré</span>}
          </div>
        </div>
      </Card>

      <Card title="Sécurité" style={{ marginTop: 14 }}>
        <div style={{ padding: 22, maxWidth: 540, fontSize: 13.5, lineHeight: 1.6 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
            <span>Authentification à deux facteurs (email)</span>
            <Pill variant="success" dot>activée par défaut</Pill>
          </div>
          <div className="faint" style={{ fontSize: 12 }}>
            Un code 6 chiffres vous est envoyé par email à chaque connexion.
            Le TOTP (app authentificateur) sera disponible prochainement.
          </div>
        </div>
      </Card>

      <DangerZone
        title="Supprimer mon compte"
        body="Soft-delete avec 30 jours de grâce. Vous pouvez restaurer le compte en vous reconnectant pendant cette période. Après quoi, vos données personnelles sont purgées (les entrées d'audit restent — intérêt légitime RGPD Art. 6.1.f)."
        confirmPhrase={me.user.email}
        confirmLabel={`Tapez votre email (${me.user.email}) pour confirmer :`}
        actionLabel="Demander la suppression"
        onConfirm={async () => {
          await api("/users/me", { method: "DELETE" });
          // The backend soft-deletes + emits an event; the SPA logs out client-side.
          window.location.href = "/";
        }}
      />
    </>
  );
}

// ---------- General tab ----------
function GeneralTab({ orgId }: { orgId: string }) {
  const [org, setOrg] = useState<OrgDTO | null>(null);
  const [saving, setSaving] = useState(false);
  const [savedAt, setSavedAt] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<OrgDTO>(`/orgs/${orgId}`).then(setOrg).catch((e) => setError(e.message));
  }, [orgId]);

  async function save() {
    if (!org) return;
    setSaving(true);
    setError(null);
    try {
      // Only send mutable fields.
      const patch = {
        name: org.name,
        legal_name: org.legal_name,
        industry: org.industry,
        country: org.country,
        legal_identifier: org.legal_identifier,
        vat_number: org.vat_number,
        address_line1: org.address_line1,
        city: org.city,
        postal_code: org.postal_code,
        website: org.website,
        description: org.description,
      };
      const updated = await api<OrgDTO>(`/orgs/${orgId}`, { method: "PATCH", body: patch });
      setOrg(updated);
      setSavedAt(Date.now());
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Erreur réseau");
    } finally {
      setSaving(false);
    }
  }

  if (!org) {
    return <Card title="Informations générales"><div style={{ padding: 22 }}>{error || "Chargement…"}</div></Card>;
  }

  return (
    <Card title="Informations générales">
      <div style={{ padding: 22, maxWidth: 540 }}>
        <Field label="Nom" value={org.name} onChange={(v) => setOrg({ ...org, name: v })} />
        <Field label="Nom légal" value={org.legal_name ?? ""} onChange={(v) => setOrg({ ...org, legal_name: v || null })} />
        <Field label="Identifiant fiscal" value={org.legal_identifier ?? ""} onChange={(v) => setOrg({ ...org, legal_identifier: v || null })} />
        <Field label="N° TVA" value={org.vat_number ?? ""} onChange={(v) => setOrg({ ...org, vat_number: v || null })} />
        <Field label="Pays (ISO α2)" value={org.country ?? ""} maxLength={2} onChange={(v) => setOrg({ ...org, country: v.toUpperCase() || null })} />
        <Field label="Secteur" value={org.industry ?? ""} onChange={(v) => setOrg({ ...org, industry: v || null })} />
        <Field label="Site web" value={org.website ?? ""} onChange={(v) => setOrg({ ...org, website: v || null })} />
        <Field label="Adresse" value={org.address_line1 ?? ""} onChange={(v) => setOrg({ ...org, address_line1: v || null })} />
        <Field label="Ville" value={org.city ?? ""} onChange={(v) => setOrg({ ...org, city: v || null })} />
        <Field label="Code postal" value={org.postal_code ?? ""} onChange={(v) => setOrg({ ...org, postal_code: v || null })} />
        {error && <div style={{ color: "#b91c1c", marginBottom: 12 }}>{error}</div>}
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <button className="btn primary" onClick={save} disabled={saving}>
            {saving ? "Enregistrement…" : "Enregistrer"}
          </button>
          {savedAt && !saving && (
            <span className="faint" style={{ fontSize: 12 }}>✓ enregistré</span>
          )}
        </div>
      </div>
      <DangerZone
        title="Supprimer cette organisation"
        body={`Suppression définitive de "${org.name}". Tous les membres perdent l'accès, les scans et rapports sont supprimés, l'audit log reste pour conformité. Seul un Owner peut déclencher cette action.`}
        confirmPhrase={org.name}
        confirmLabel={`Tapez le nom de l'organisation (${org.name}) pour confirmer :`}
        actionLabel="Supprimer l'organisation"
        onConfirm={async () => {
          await api(`/orgs/${orgId}`, { method: "DELETE" });
          window.location.href = "/";
        }}
      />
    </Card>
  );
}

// ---------- Reusable danger zone (account / org deletion) ----------
function DangerZone({
  title, body, confirmPhrase, confirmLabel, actionLabel, onConfirm,
}: {
  title: string;
  body: string;
  confirmPhrase: string;
  confirmLabel: string;
  actionLabel: string;
  onConfirm: () => Promise<void>;
}) {
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canConfirm = typed === confirmPhrase && !busy;

  async function go() {
    if (!canConfirm) return;
    setBusy(true);
    setError(null);
    try {
      await onConfirm();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Erreur — réessayez ou contactez le support.");
      setBusy(false);
    }
  }

  return (
    <Card
      title={
        <span style={{ display: "flex", alignItems: "center", gap: 8, color: "var(--critical)" }}>
          <Icon name="alert" size={14} /> Zone à risque
        </span>
      }
      style={{ marginTop: 14, border: "1px solid var(--critical)", background: "var(--critical-bg)" }}
    >
      <div style={{ padding: 22, maxWidth: 540 }}>
        <h3 style={{ margin: "0 0 8px", fontSize: 14, fontWeight: 600 }}>{title}</h3>
        <p className="muted" style={{ fontSize: 13, lineHeight: 1.55, margin: "0 0 16px" }}>{body}</p>
        {!open ? (
          <button className="btn danger" onClick={() => setOpen(true)}>
            {actionLabel}
          </button>
        ) : (
          <div
            style={{
              padding: 14, background: "var(--bg)",
              border: "1px solid var(--critical)", borderRadius: 8,
            }}
          >
            <div className="field">
              <label>{confirmLabel}</label>
              <input
                value={typed}
                onChange={(e) => setTyped(e.target.value)}
                placeholder={confirmPhrase}
                autoFocus
                spellCheck={false}
              />
            </div>
            {error && (
              <div style={{ color: "var(--critical)", fontSize: 12, marginBottom: 10 }}>
                {error}
              </div>
            )}
            <div style={{ display: "flex", gap: 8 }}>
              <button className="btn danger" onClick={go} disabled={!canConfirm}>
                {busy ? "Suppression…" : actionLabel}
              </button>
              <button className="btn" onClick={() => { setOpen(false); setTyped(""); setError(null); }}>
                Annuler
              </button>
            </div>
          </div>
        )}
      </div>
    </Card>
  );
}

function Field({ label, value, onChange, maxLength }: { label: string; value: string; onChange: (v: string) => void; maxLength?: number }) {
  return (
    <div className="field">
      <label>{label}</label>
      <input value={value} onChange={(e) => onChange(e.target.value)} maxLength={maxLength} />
    </div>
  );
}

// ---------- Audit tab ----------
function AuditTab({ orgId }: { orgId: string }) {
  const [entries, setEntries] = useState<AuditEntry[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const page = await api<PageResp<AuditEntry>>(`/orgs/${orgId}/audit?limit=50&offset=${offset}`);
      setEntries(page.items);
      setTotal(page.total);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Erreur réseau");
    } finally {
      setLoading(false);
    }
  }, [orgId, offset]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <Card title="Audit logs" subtitle="Append-only · chaîne d'intégrité SHA-256">
      {error && <div style={{ padding: 12, color: "#b91c1c" }}>{error}</div>}
      <table className="tbl">
        <thead>
          <tr>
            <th>Quand</th>
            <th>Action</th>
            <th>Cible</th>
            <th>Sévérité</th>
            <th>IP</th>
          </tr>
        </thead>
        <tbody>
          {loading && <tr><td colSpan={5} className="faint" style={{ padding: 12 }}>Chargement…</td></tr>}
          {!loading && entries.length === 0 && (
            <tr><td colSpan={5} className="faint" style={{ padding: 12 }}>Aucune entrée.</td></tr>
          )}
          {entries.map((e) => (
            <tr key={e.id}>
              <td className="faint" style={{ fontSize: 11.5 }}>
                {new Date(e.created_at).toLocaleString()}
              </td>
              <td className="mono" style={{ fontSize: 11.5 }}>{e.action}</td>
              <td className="mono" style={{ fontSize: 11.5 }}>
                {e.target_type}{e.target_id ? `:${e.target_id.slice(0, 8)}` : ""}
              </td>
              <td>
                <Pill variant={e.severity === "critical" ? "critical" : e.severity === "warning" ? "warning" : "default"}>
                  {e.severity}
                </Pill>
              </td>
              <td className="mono faint" style={{ fontSize: 11 }}>{e.ip_address ?? "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: 12 }}>
        <div className="faint" style={{ fontSize: 12 }}>
          {offset + 1}–{Math.min(offset + entries.length, total)} sur {total}
        </div>
        <div style={{ display: "flex", gap: 6 }}>
          <button className="btn sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 50))}>Précédent</button>
          <button className="btn sm" disabled={offset + entries.length >= total} onClick={() => setOffset(offset + 50)}>Suivant</button>
        </div>
      </div>
    </Card>
  );
}

// ---------- Compliance tab ----------
function ComplianceTab({ orgId }: { orgId: string }) {
  const [policy, setPolicy] = useState<PolicyStatus | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<PolicyStatus>(`/orgs/${orgId}/policy/status`).then(setPolicy).catch((e) => setError(e.message));
  }, [orgId]);

  return (
    <Card title="Conformité" subtitle="RGPD · eIDAS · Loi 2017-20 (Code du numérique du Bénin)">
      <div style={{ padding: 22, display: "grid", gap: 16 }}>
        <Row label="Charte de sécurité">
          {policy?.signed ? (
            <Pill variant="success" dot>signée ({policy.signed_locale?.toUpperCase()}, version {policy.signed_version})</Pill>
          ) : policy?.needs_resign ? (
            <Pill variant="warning" dot>nouvelle version disponible</Pill>
          ) : (
            <Pill variant="critical" dot>non signée</Pill>
          )}
        </Row>
        {policy?.signed_at && (
          <Row label="Signée le">
            <span className="mono" style={{ fontSize: 12 }}>{new Date(policy.signed_at).toLocaleString()}</span>
          </Row>
        )}
        {policy?.signed_via && (
          <Row label="Méthode">
            <Pill>{policy.signed_via === "code" ? "Code OTP par email" : "Signature en ligne"}</Pill>
          </Row>
        )}
        <Row label="Version courante">
          <span className="mono" style={{ fontSize: 12 }}>{policy?.current_policy_version ?? "—"}</span>
        </Row>
        <Row label="Droit à l'effacement (RGPD Art. 17 / Bénin Art. 391)">
          <a href="/settings#delete-account" className="faint" style={{ fontSize: 12 }}>
            Demander la suppression du compte →
          </a>
        </Row>
        {error && <div style={{ color: "#b91c1c" }}>{error}</div>}
      </div>
    </Card>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div style={{ display: "grid", gridTemplateColumns: "260px 1fr", alignItems: "center", gap: 16 }}>
      <div className="faint" style={{ fontSize: 12, textTransform: "uppercase", letterSpacing: "0.04em" }}>{label}</div>
      <div>{children}</div>
    </div>
  );
}

// ---------- Coming-soon ----------
function ComingSoon({ tab }: { tab: Tab }) {
  const labels: Record<Tab, string> = {
    account: "Profil & sécurité",
    general: "Général",
    audit: "Audit",
    compliance: "Conformité",
    api: "Clés API",
    webhooks: "Webhooks",
    billing: "Facturation & quotas",
  };
  return (
    <div className="empty" style={{ padding: 40, textAlign: "center" }}>
      <Icon name="settings" size={28} />
      <h3>{labels[tab]} — bientôt</h3>
      <p className="faint">Cette section sera disponible dans une prochaine version.</p>
    </div>
  );
}
