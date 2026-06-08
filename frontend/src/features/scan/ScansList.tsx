import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { Card, Pill } from "@/components/UI";
import { api, ApiError } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { fetchEngines } from "@/lib/catalog";
import { activeOrgId } from "@/types/api";
import type { EngineDTO, ScanDTO, TargetDTO } from "@/types/api";

// All scans the org has launched. Filter chips for "active" vs "terminated"
// so an operator can see at a glance what's running right now.

type Filter = "all" | "active" | "done" | "failed";

export function ScansList() {
  const nav = useNavigate();
  const orgId = useAuthStore((s) => activeOrgId(s.me));

  const [scans, setScans] = useState<ScanDTO[] | null>(null);
  const [targets, setTargets] = useState<TargetDTO[] | null>(null);
  const [engines, setEngines] = useState<Record<string, EngineDTO>>({});
  const [filter, setFilter] = useState<Filter>("all");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!orgId) return;
    let cancelled = false;
    (async () => {
      try {
        const [scs, tgts, engs] = await Promise.all([
          api<ScanDTO[]>(`/orgs/${orgId}/scans`),
          api<TargetDTO[]>(`/orgs/${orgId}/targets`),
          fetchEngines(),
        ]);
        if (cancelled) return;
        setScans(scs);
        setTargets(tgts);
        const map: Record<string, EngineDTO> = {};
        for (const e of engs) map[e.slug] = e;
        setEngines(map);
      } catch (e) {
        if (!cancelled) {
          setError(e instanceof ApiError ? e.message : "Erreur de chargement");
        }
      }
    })();
    return () => { cancelled = true; };
  }, [orgId]);

  const targetById = useMemo(() => {
    const m = new Map<string, TargetDTO>();
    for (const t of targets ?? []) m.set(t.id, t);
    return m;
  }, [targets]);

  const counts = useMemo(() => {
    const c = { all: 0, active: 0, done: 0, failed: 0 };
    for (const s of scans ?? []) {
      c.all += 1;
      if (isActive(s.status)) c.active += 1;
      else if (s.status === "completed") c.done += 1;
      else if (s.status === "failed" || s.status === "cancelled") c.failed += 1;
    }
    return c;
  }, [scans]);

  const filtered = useMemo(() => {
    const all = scans ?? [];
    if (filter === "all") return all;
    if (filter === "active") return all.filter((s) => isActive(s.status));
    if (filter === "done") return all.filter((s) => s.status === "completed");
    return all.filter((s) => s.status === "failed" || s.status === "cancelled");
  }, [scans, filter]);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Scans</h1>
          <div className="page-subtitle">
            Historique complet · cliquez sur un scan pour voir le détail par moteur
          </div>
        </div>
        <div className="page-header-actions">
          <button className="btn primary" onClick={() => nav("/scans/new")}>
            <Icon name="plus" size={13} /> Nouveau scan
          </button>
        </div>
      </div>

      {error && (
        <div className="card" style={{ padding: 12, marginBottom: 14, color: "var(--danger)", fontSize: 13 }}>
          <Icon name="alert" size={13} /> {error}
        </div>
      )}

      <div
        className="card"
        style={{ padding: 10, marginBottom: 14, display: "flex", gap: 6, flexWrap: "wrap" }}
      >
        <FilterChip label="Tous" count={counts.all} active={filter === "all"} onClick={() => setFilter("all")} />
        <FilterChip label="En cours" count={counts.active} active={filter === "active"} onClick={() => setFilter("active")} live={counts.active > 0} />
        <FilterChip label="Terminés" count={counts.done} active={filter === "done"} onClick={() => setFilter("done")} />
        <FilterChip label="Échecs" count={counts.failed} active={filter === "failed"} onClick={() => setFilter("failed")} />
      </div>

      <Card title={`${filtered.length} scan${filtered.length > 1 ? "s" : ""}`}>
        {scans === null ? (
          <div style={{ padding: 18, fontSize: 13, color: "var(--text-faint)" }}>Chargement…</div>
        ) : filtered.length === 0 ? (
          <div style={{ padding: 28, textAlign: "center" }}>
            <Icon name="scan" size={24} className="faint" />
            <div style={{ fontSize: 14, fontWeight: 500, marginTop: 10 }}>
              {filter === "all" ? "Aucun scan encore" : "Aucun scan dans cette catégorie"}
            </div>
            <div className="faint" style={{ fontSize: 12, marginTop: 4 }}>
              Lance ton premier scan OSINT en quelques clics.
            </div>
            <button className="btn primary sm" style={{ marginTop: 14 }} onClick={() => nav("/scans/new")}>
              Lancer un scan
            </button>
          </div>
        ) : (
          <table className="tbl">
            <thead>
              <tr>
                <th>Cible</th>
                <th>Statut</th>
                <th>Moteurs</th>
                <th>Profil</th>
                <th>Demandé</th>
                <th>Durée</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((s) => {
                const t = targetById.get(s.target_id);
                const engineNames = s.requested_engine_slugs
                  .map((slug) => engines[slug]?.name ?? slug)
                  .join(" · ");
                return (
                  <tr key={s.id} onClick={() => nav(`/scans/${s.id}`)} style={{ cursor: "pointer" }}>
                    <td>
                      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                        {t && <Pill>{t.type}</Pill>}
                        <span className="mono" style={{ wordBreak: "break-all" }}>
                          {t?.value ?? s.target_id.slice(0, 8)}
                        </span>
                      </div>
                    </td>
                    <td>
                      <Pill variant={statusVariant(s.status)} dot>{statusLabel(s.status)}</Pill>
                    </td>
                    <td className="muted" style={{ fontSize: 12, maxWidth: 280, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {engineNames}
                    </td>
                    <td className="muted" style={{ fontSize: 12 }}>{s.profile}</td>
                    <td className="faint" style={{ fontSize: 12 }}>{relativeTime(s.requested_at)}</td>
                    <td className="tabular faint" style={{ fontSize: 12 }}>
                      {durationLabel(s.started_at, s.finished_at)}
                    </td>
                    <td style={{ textAlign: "right" }}>
                      <Icon name="chev-right" size={14} className="faint" />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  );
}

// ---- Helpers ---------------------------------------------------------------

function FilterChip({
  label, count, active, onClick, live,
}: {
  label: string;
  count: number;
  active: boolean;
  onClick: () => void;
  live?: boolean;
}) {
  return (
    <button
      className={`btn sm ${active ? "primary" : ""}`}
      onClick={onClick}
      style={{ display: "flex", alignItems: "center", gap: 6 }}
    >
      {live && <span className="sev critical" style={{ width: 6, height: 6, boxShadow: "none" }} />}
      {label}
      <span className="faint" style={{ marginLeft: 2 }}>{count}</span>
    </button>
  );
}

function isActive(s: string): boolean {
  return s === "queued" || s === "running" || s === "aggregating" || s === "verifying";
}

function statusLabel(s: string): string {
  switch (s) {
    case "queued": return "en file";
    case "running": return "en cours";
    case "aggregating": return "agrégation";
    case "verifying": return "vérification";
    case "completed": return "terminé";
    case "failed": return "échec";
    case "cancelled": return "annulé";
    default: return s;
  }
}

function statusVariant(s: string): "human" | "success" | "warning" | "default" {
  switch (s) {
    case "running":
    case "aggregating":
    case "verifying":
      return "human";
    case "completed": return "success";
    case "failed":
    case "cancelled":
      return "warning";
    default: return "default";
  }
}

function relativeTime(iso: string): string {
  const diffMs = Date.now() - new Date(iso).getTime();
  if (diffMs < 0) return "à l'instant";
  const s = Math.floor(diffMs / 1000);
  if (s < 60) return `il y a ${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `il y a ${m} min`;
  const h = Math.floor(m / 60);
  if (h < 24) return `il y a ${h} h`;
  const d = Math.floor(h / 24);
  if (d < 30) return `il y a ${d} j`;
  return new Date(iso).toLocaleDateString();
}

function durationLabel(started: string | null, finished: string | null): string {
  if (!started) return "—";
  const end = finished ? new Date(finished).getTime() : Date.now();
  const sec = Math.max(0, Math.round((end - new Date(started).getTime()) / 1000));
  if (sec < 60) return `${sec}s`;
  return `${Math.floor(sec / 60)}m ${sec % 60}s`;
}
