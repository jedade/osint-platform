// Team & permissions page — wired to the real iam-service endpoints:
//   GET    /orgs/{id}/members             — list memberships
//   GET    /orgs/{id}/invitations         — pending invitations
//   GET    /orgs/{id}/roles               — available roles + permissions
//   POST   /orgs/{id}/invitations         — invite by email + role
//   PUT    /orgs/{id}/members/{uid}/role  — change role
//   DELETE /orgs/{id}/members/{uid}       — remove
//   DELETE /orgs/{id}/invitations/{id}    — revoke pending invite
import { useCallback, useEffect, useMemo, useState } from "react";
import { Icon } from "@/components/Icon";
import { Card, Pill } from "@/components/UI";
import { api, ApiError } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { activeOrgId, type InvitationIssuedResponse } from "@/types/api";

interface MembershipDTO {
  id: string;
  organization_id: string;
  user_id: string;
  role_id: string;
  role_slug: string | null;
  joined_at: string;
}
interface InvitationDTO {
  id: string;
  organization_id: string;
  email: string;
  role_id: string;
  status: string;
  expires_at: string;
  created_at: string;
}
interface RoleDTO {
  id: string;
  slug: string;
  name: string;
  description: string | null;
  is_system: boolean;
  organization_id: string | null;
  permissions: string[];
}

export function Team() {
  const orgId = useAuthStore((s) => activeOrgId(s.me));
  const myRole = useAuthStore((s) => s.me?.active_organization?.role_slug || "");
  const canInvite = useMemo(
    () => myRole === "owner" || myRole === "admin",
    [myRole],
  );

  const [members, setMembers] = useState<MembershipDTO[]>([]);
  const [invites, setInvites] = useState<InvitationDTO[]>([]);
  const [roles, setRoles] = useState<RoleDTO[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showInvite, setShowInvite] = useState(false);

  const refresh = useCallback(async () => {
    if (!orgId) return;
    setError(null);
    try {
      const [m, i, r] = await Promise.all([
        api<MembershipDTO[]>(`/orgs/${orgId}/members`),
        api<InvitationDTO[]>(`/orgs/${orgId}/invitations`),
        api<RoleDTO[]>(`/orgs/${orgId}/roles`),
      ]);
      setMembers(m);
      setInvites(i);
      setRoles(r);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Network error");
    } finally {
      setLoading(false);
    }
  }, [orgId]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  if (!orgId) {
    return <div style={{ padding: 32 }}>Aucune organisation active.</div>;
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Équipe & permissions</h1>
          <div className="page-subtitle">
            {members.length} membre{members.length > 1 ? "s" : ""} · {roles.length} rôle{roles.length > 1 ? "s" : ""} ·{" "}
            {invites.length} invitation{invites.length > 1 ? "s" : ""} en attente
          </div>
        </div>
        <div className="page-header-actions">
          {canInvite && (
            <button className="btn primary" onClick={() => setShowInvite(true)}>
              <Icon name="plus" size={13} /> Inviter
            </button>
          )}
        </div>
      </div>

      {error && (
        <div style={{ padding: 12, background: "var(--err-bg, #fef2f2)", color: "#b91c1c", marginBottom: 12, borderRadius: 6 }}>
          {error}
        </div>
      )}

      <div style={{ display: "grid", gridTemplateColumns: "1fr 320px", gap: 14 }}>
        <Card title={loading ? "Membres (chargement…)" : "Membres"}>
          <table className="tbl">
            <thead>
              <tr>
                <th>Utilisateur</th>
                <th>Rôle</th>
                <th>Membre depuis</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {members.map((m) => (
                <MemberRow
                  key={m.id}
                  orgId={orgId}
                  membership={m}
                  roles={roles}
                  canMutate={canInvite}
                  onChanged={refresh}
                />
              ))}
            </tbody>
          </table>
        </Card>

        <div>
          <Card title="Invitations en attente">
            <div style={{ padding: 14 }}>
              {invites.length === 0 && (
                <div className="faint" style={{ fontSize: 12 }}>Aucune.</div>
              )}
              {invites.map((i) => (
                <InvitationRow
                  key={i.id}
                  orgId={orgId}
                  invitation={i}
                  roles={roles}
                  canMutate={canInvite}
                  onChanged={refresh}
                />
              ))}
            </div>
          </Card>

          <Card title="Rôles" style={{ marginTop: 14 }}>
            <div style={{ padding: 14 }}>
              {roles.map((r) => (
                <div key={r.id} style={{ padding: "8px 0", borderBottom: "1px solid var(--border-subtle)" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <span style={{ fontWeight: 500, fontSize: 13 }}>{r.name}</span>
                    <span className="faint mono" style={{ fontSize: 11 }}>{r.permissions.length} perms</span>
                  </div>
                  <div className="faint" style={{ fontSize: 11, marginTop: 2 }}>
                    {r.description || r.permissions.slice(0, 3).join(", ") + (r.permissions.length > 3 ? "…" : "")}
                  </div>
                </div>
              ))}
            </div>
          </Card>
        </div>
      </div>

      {showInvite && (
        <InviteDialog
          orgId={orgId}
          roles={roles}
          onClose={() => setShowInvite(false)}
          onInvited={() => {
            setShowInvite(false);
            refresh();
          }}
        />
      )}
    </div>
  );
}

function MemberRow({
  orgId, membership, roles, canMutate, onChanged,
}: {
  orgId: string;
  membership: MembershipDTO;
  roles: RoleDTO[];
  canMutate: boolean;
  onChanged: () => void;
}) {
  const [acting, setActing] = useState(false);
  const role = roles.find((r) => r.id === membership.role_id);

  async function changeRole(roleId: string) {
    if (!canMutate || acting) return;
    setActing(true);
    try {
      await api(`/orgs/${orgId}/members/${membership.user_id}/role`, {
        method: "PUT",
        body: { role_id: roleId },
      });
      onChanged();
    } finally {
      setActing(false);
    }
  }

  async function remove() {
    if (!canMutate || acting) return;
    if (!confirm("Retirer ce membre de l'organisation ?")) return;
    setActing(true);
    try {
      await api(`/orgs/${orgId}/members/${membership.user_id}`, { method: "DELETE" });
      onChanged();
    } finally {
      setActing(false);
    }
  }

  return (
    <tr>
      <td>
        <div className="mono" style={{ fontSize: 12 }}>{membership.user_id.slice(0, 8)}…</div>
      </td>
      <td>
        {canMutate ? (
          <select
            value={membership.role_id}
            onChange={(e) => changeRole(e.target.value)}
            disabled={acting}
            style={{ fontSize: 12 }}
          >
            {roles.map((r) => (
              <option key={r.id} value={r.id}>{r.name}</option>
            ))}
          </select>
        ) : (
          <Pill variant={role?.slug === "owner" ? "human" : "default"}>{role?.name || "—"}</Pill>
        )}
      </td>
      <td className="muted" style={{ fontSize: 12 }}>
        {new Date(membership.joined_at).toLocaleDateString()}
      </td>
      <td>
        {canMutate && (
          <button
            className="btn ghost sm"
            onClick={remove}
            disabled={acting}
            title="Retirer"
          >
            <Icon name="x" size={12} />
          </button>
        )}
      </td>
    </tr>
  );
}

function InvitationRow({
  orgId, invitation, roles, canMutate, onChanged,
}: {
  orgId: string;
  invitation: InvitationDTO;
  roles: RoleDTO[];
  canMutate: boolean;
  onChanged: () => void;
}) {
  const role = roles.find((r) => r.id === invitation.role_id);
  const [revoking, setRevoking] = useState(false);

  async function revoke() {
    if (!canMutate || revoking) return;
    setRevoking(true);
    try {
      await api(`/orgs/${orgId}/invitations/${invitation.id}`, { method: "DELETE" });
      onChanged();
    } finally {
      setRevoking(false);
    }
  }

  return (
    <div
      style={{
        display: "flex", justifyContent: "space-between", alignItems: "center",
        padding: "8px 0", borderBottom: "1px solid var(--border-subtle)",
      }}
    >
      <div>
        <div className="mono" style={{ fontSize: 12.5 }}>{invitation.email}</div>
        <div className="faint" style={{ fontSize: 11 }}>
          {role?.name || "—"} · envoyée {new Date(invitation.created_at).toLocaleDateString()}
        </div>
      </div>
      {canMutate && (
        <button className="btn ghost sm" onClick={revoke} disabled={revoking}>
          Révoquer
        </button>
      )}
    </div>
  );
}

function InviteDialog({
  orgId, roles, onClose, onInvited,
}: {
  orgId: string;
  roles: RoleDTO[];
  onClose: () => void;
  onInvited: () => void;
}) {
  const nonOwnerRoles = roles.filter((r) => r.slug !== "owner");
  const [email, setEmail] = useState("");
  const [roleId, setRoleId] = useState(nonOwnerRoles[0]?.id ?? "");
  const [submitting, setSubmitting] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  // After a successful POST we keep the dialog open and show the accept_url
  // so the inviter can copy/paste it manually if the email never arrives.
  const [issued, setIssued] = useState<InvitationIssuedResponse | null>(null);
  const [copied, setCopied] = useState(false);

  async function submit() {
    if (!email.includes("@") || !roleId) return;
    setSubmitting(true);
    setErr(null);
    try {
      const resp = await api<InvitationIssuedResponse>(`/orgs/${orgId}/invitations`, {
        method: "POST",
        body: { email, role_id: roleId },
      });
      setIssued(resp);
      // Trigger the parent reload so the pending-invites list refreshes,
      // but DON'T close — the inviter needs to see/copy the link.
      onInvited();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Erreur réseau");
    } finally {
      setSubmitting(false);
    }
  }

  async function copyLink() {
    if (!issued) return;
    try {
      await navigator.clipboard.writeText(issued.accept_url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Permission denied — fall back to manual selection (the input is
      // readOnly so the user can still long-press/select it).
    }
  }

  return (
    <div
      onClick={onClose}
      style={{
        position: "fixed", inset: 0, background: "rgba(0,0,0,0.5)",
        display: "grid", placeItems: "center", zIndex: 100,
      }}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        style={{
          background: "var(--bg-elev)", padding: 24, borderRadius: 12,
          minWidth: 360, maxWidth: 520,
        }}
      >
        <h3 style={{ marginTop: 0 }}>
          {issued ? "Invitation créée" : "Inviter un membre"}
        </h3>

        {!issued ? (
          <>
            <div className="field">
              <label>Email</label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="member@example.com"
                autoFocus
              />
            </div>
            <div className="field">
              <label>Rôle</label>
              <select value={roleId} onChange={(e) => setRoleId(e.target.value)}>
                {nonOwnerRoles.map((r) => (
                  <option key={r.id} value={r.id}>{r.name}</option>
                ))}
              </select>
            </div>
            {err && <div style={{ color: "#b91c1c", marginBottom: 12 }}>{err}</div>}
            <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
              <button className="btn" onClick={onClose}>Annuler</button>
              <button className="btn primary" disabled={submitting || !email || !roleId} onClick={submit}>
                {submitting ? "Envoi…" : "Envoyer l'invitation"}
              </button>
            </div>
          </>
        ) : (
          <>
            <div
              style={{
                padding: 12,
                borderRadius: 8,
                background: "var(--success-bg, rgba(34,197,94,0.1))",
                border: "1px solid var(--success, #16a34a)",
                marginBottom: 14,
                fontSize: 13, lineHeight: 1.5,
              }}
            >
              Email d'invitation envoyé à <b>{email}</b> (si SMTP configuré).
              Si la personne ne reçoit rien sous 5 min, copiez le lien
              ci-dessous et partagez-le directement.
            </div>

            <div className="field" style={{ marginBottom: 4 }}>
              <label>Lien d'invitation</label>
              <input
                readOnly
                value={issued.accept_url}
                className="mono"
                style={{ fontSize: 11.5 }}
                onClick={(e) => (e.target as HTMLInputElement).select()}
              />
            </div>
            <div className="faint" style={{ fontSize: 11, marginBottom: 14 }}>
              Valide selon le TTL configuré (par défaut 7 jours).
            </div>

            <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
              <button className="btn" onClick={copyLink}>
                {copied ? "✓ Copié" : "Copier le lien"}
              </button>
              <button className="btn primary" onClick={onClose}>Terminer</button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
