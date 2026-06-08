import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { Card, Pill } from "@/components/UI";
import { ScoreGauge, ScoreTrend } from "@/components/ScoreGauge";
import { api, ApiError } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { activeOrgId } from "@/types/api";
import type {
  ScanDTO,
  ScanScoreDTO,
  ScoreHistoryPointDTO,
  TargetAssetsDTO,
  TargetDTO,
} from "@/types/api";

// Per-target dashboard:
//   - Header: target value/type, last-scan info
//   - Score gauge + trend (if scored)
//   - Assets summary (IPs, mail, NS, CNAME, TXT)
//   - Scan history (clickable to /scans/:id)
//
// All data comes from real endpoints. No mock left.

export function TargetDetail() {
  const { id: targetId } = useParams<{ id: string }>();
  const nav = useNavigate();
  const orgId = useAuthStore((s) => activeOrgId(s.me));

  const [target, setTarget] = useState<TargetDTO | null>(null);
  const [assets, setAssets] = useState<TargetAssetsDTO | null>(null);
  const [scans, setScans] = useState<ScanDTO[] | null>(null);
  const [score, setScore] = useState<ScanScoreDTO | null>(null);
  const [trend, setTrend] = useState<number[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!orgId || !targetId) return;
    let cancelled = false;
    (async () => {
      try {
        const [t, a, allScans, history] = await Promise.all([
          api<TargetDTO>(`/orgs/${orgId}/targets/${targetId}`),
          api<TargetAssetsDTO>(`/orgs/${orgId}/targets/${targetId}/assets`).catch(() => null),
          api<ScanDTO[]>(`/orgs/${orgId}/scans`),
          api<ScoreHistoryPointDTO[]>(`/orgs/${orgId}/targets/${targetId}/scores`).catch(() => [] as ScoreHistoryPointDTO[]),
        ]);
        if (cancelled) return;
        setTarget(t);
        setAssets(a);
        // Filter scans for this target client-side (no per-target /scans endpoint)
        setScans(allScans.filter((s) => s.target_id === targetId));
        if (history.length > 0) {
          // History is most-recent first → reverse for chronological trend
          setTrend(history.slice().reverse().map((p) => p.total));
          // Latest score = first item of history (after reverse it's the last)
          // Use the per-scan endpoint for the full score object
          try {
            const latestScanId = history[0].scan_id;
            const s = await api<ScanScoreDTO>(`/orgs/${orgId}/scans/${latestScanId}/score`);
            if (!cancelled) setScore(s);
          } catch { /* non-fatal */ }
        }
      } catch (e) {
        if (!cancelled) setError(e instanceof ApiError ? e.message : "Erreur de chargement");
      }
    })();
    return () => { cancelled = true; };
  }, [orgId, targetId]);

  if (!targetId) return <div className="card" style={{ padding: 18 }}>Cible invalide.</div>;
  if (error) {
    return (
      <div className="card" style={{ padding: 18, color: "var(--danger)" }}>
        <Icon name="alert" size={13} /> {error}
      </div>
    );
  }
  if (!target) {
    return <div className="card" style={{ padding: 18, color: "var(--text-faint)" }}>Chargement…</div>;
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="faint" style={{ fontSize: 12, marginBottom: 4 }}>
            <a style={{ cursor: "pointer", color: "var(--human)" }} onClick={() => nav("/targets")}>
              ← toutes les cibles
            </a>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <h1 className="page-title mono" style={{ fontSize: 22 }}>{target.value}</h1>
            <Pill>{target.type}</Pill>
          </div>
          <div className="page-subtitle">
            Ajoutée {relativeTime(target.created_at)}
            {assets?.last_scan_at && ` · dernier scan ${relativeTime(assets.last_scan_at)}`}
          </div>
        </div>
        <div className="page-header-actions">
          <button className="btn" onClick={() => nav("/graph")}>
            <Icon name="graph" size={13} /> Voir graphe
          </button>
          {assets?.last_scan_id && (
            <button className="btn ai" onClick={() => nav(`/scans/${assets.last_scan_id}/report`)}>
              <Icon name="sparkles" size={13} /> Rapport IA
            </button>
          )}
          <button className="btn primary" onClick={() => nav("/scans/new")}>
            <Icon name="scan" size={13} /> Relancer scan
          </button>
        </div>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "320px 1fr", gap: 14, marginBottom: 18 }}>
        <Card title="Score sécurité">
          <div style={{ padding: 18, display: "flex", flexDirection: "column", alignItems: "center", gap: 12 }}>
            {score ? (
              <>
                <ScoreGauge total={score.total} grade={score.grade} size={120} />
                {trend && trend.length > 1 && (
                  <div style={{ width: "100%", textAlign: "center" }}>
                    <div className="faint" style={{ fontSize: 10.5, marginBottom: 4, textTransform: "uppercase", letterSpacing: "0.05em" }}>
                      Évolution ({trend.length} scan{trend.length > 1 ? "s" : ""})
                    </div>
                    <ScoreTrend values={trend} width={220} height={36} />
                  </div>
                )}
              </>
            ) : (
              <div style={{ textAlign: "center", padding: "10px 0" }}>
                <Icon name="shield" size={26} className="faint" />
                <div className="faint" style={{ fontSize: 12, marginTop: 8 }}>
                  Aucun score disponible — lance un scan pour calculer.
                </div>
              </div>
            )}
          </div>
        </Card>

        <Card title="Actifs détectés" subtitle="Issus du dernier scan DNS terminé">
          {assets ? <AssetsGrid assets={assets} /> : (
            <div className="faint" style={{ padding: 18, fontSize: 13 }}>Chargement…</div>
          )}
        </Card>
      </div>

      <Card
        title="Historique des scans"
        subtitle={scans !== null ? `${scans.length} scan${scans.length > 1 ? "s" : ""}` : undefined}
      >
        {scans === null ? (
          <div className="faint" style={{ padding: 18 }}>Chargement…</div>
        ) : scans.length === 0 ? (
          <div style={{ padding: 18, textAlign: "center" }}>
            <Icon name="scan" size={22} className="faint" />
            <div style={{ fontSize: 13, marginTop: 8 }}>Aucun scan effectué pour cette cible.</div>
            <button className="btn primary sm" style={{ marginTop: 12 }} onClick={() => nav("/scans/new")}>
              Lancer le premier
            </button>
          </div>
        ) : (
          <table className="tbl">
            <thead>
              <tr>
                <th>Statut</th>
                <th>Moteurs</th>
                <th>Profil</th>
                <th>Demandé</th>
                <th>Durée</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {scans.map((s) => (
                <tr key={s.id} style={{ cursor: "pointer" }} onClick={() => nav(`/scans/${s.id}`)}>
                  <td><Pill variant={statusVariant(s.status)} dot>{statusLabel(s.status)}</Pill></td>
                  <td className="tabular muted" style={{ fontSize: 12 }}>
                    {s.requested_engine_slugs.length}
                  </td>
                  <td className="muted" style={{ fontSize: 12 }}>{s.profile}</td>
                  <td className="faint" style={{ fontSize: 12 }}>{relativeTime(s.requested_at)}</td>
                  <td className="tabular faint" style={{ fontSize: 12 }}>
                    {durationLabel(s.started_at, s.finished_at)}
                  </td>
                  <td style={{ textAlign: "right" }}>
                    <Icon name="chev-right" size={13} className="faint" />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  );
}

// ---- Sub-components --------------------------------------------------------

function AssetsGrid({ assets }: { assets: TargetAssetsDTO }) {
  const subs = assets.subdomains ?? [];
  const tiles: { icon: "globe" | "mail" | "world" | "shield" | "key" | "graph"; label: string; count: number; items: string[] }[] = [
    { icon: "globe", label: "Adresses IP", count: assets.ips.length,
      items: assets.ips.map((i) => `IPv${i.version} · ${i.value}`) },
    { icon: "mail", label: "Serveurs mail (MX)", count: assets.mail_servers.length,
      items: assets.mail_servers.map((m) => m.priority != null ? `${m.priority} · ${m.value}` : m.value) },
    { icon: "world", label: "Serveurs DNS (NS)", count: assets.name_servers.length,
      items: assets.name_servers.map((n) => n.value) },
    { icon: "shield", label: "Alias (CNAME)", count: assets.aliases.length,
      items: assets.aliases.map((a) => a.value) },
    { icon: "key", label: "Politiques TXT", count: assets.txt_records.length,
      items: assets.txt_records.map((t) => `${t.kind.toUpperCase()} — ${t.raw.slice(0, 60)}${t.raw.length > 60 ? "…" : ""}`) },
    { icon: "graph", label: "Sous-domaines", count: subs.length,
      items: subs.map((s) => `${s.value}${s.sources.length >= 2 ? ` (✓ ${s.sources.length})` : ""}`) },
  ];
  const total = tiles.reduce((sum, t) => sum + t.count, 0);
  if (total === 0) {
    return (
      <div style={{ padding: 28, textAlign: "center" }}>
        <Icon name="alert" size={22} className="faint" />
        <div style={{ fontSize: 13, marginTop: 8 }}>
          {assets.last_scan_id
            ? "Le dernier scan n'a retourné aucun actif."
            : "Cette cible n'a pas encore été scannée."}
        </div>
      </div>
    );
  }
  return (
    <div style={{ padding: 14, display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 10 }}>
      {tiles.map((tile) => (
        <div
          key={tile.label}
          style={{
            border: "1px solid var(--border-subtle)", borderRadius: 8, padding: 12,
            opacity: tile.count === 0 ? 0.5 : 1,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6 }}>
            <Icon name={tile.icon} size={14} className="muted" />
            <span style={{ fontSize: 12.5, fontWeight: 500 }}>{tile.label}</span>
            <span className="tabular faint" style={{ fontSize: 11, marginLeft: "auto" }}>{tile.count}</span>
          </div>
          {tile.items.length === 0 ? (
            <div className="faint" style={{ fontSize: 11 }}>—</div>
          ) : (
            <ul style={{ margin: 0, paddingLeft: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: 3 }}>
              {tile.items.slice(0, 4).map((it, i) => (
                <li key={i} className="mono" style={{ fontSize: 11.5, wordBreak: "break-all" }}>{it}</li>
              ))}
              {tile.items.length > 4 && (
                <li className="faint" style={{ fontSize: 11 }}>+ {tile.items.length - 4}</li>
              )}
            </ul>
          )}
        </div>
      ))}
    </div>
  );
}

// ---- Helpers ---------------------------------------------------------------

function statusLabel(s: string): string {
  switch (s) {
    case "queued": return "en file";
    case "running": return "en cours";
    case "aggregating": return "agrégation";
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
