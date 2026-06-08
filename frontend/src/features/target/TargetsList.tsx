import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { Card, Pill } from "@/components/UI";
import { ScoreTrend, scoreColor } from "@/components/ScoreGauge";
import { api, ApiError } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { activeOrgId } from "@/types/api";
import type {
  InventoryDTO,
  ScanScoreDTO,
  ScoreHistoryPointDTO,
  TargetAssetsDTO,
  TargetDTO,
} from "@/types/api";

// Tenant's full target inventory. One row per target with:
//   - identification (type + value)
//   - asset summary (counts derived from latest DNS scan)
//   - latest score + trend sparkline (from /scores/latest + /targets/{id}/scores)
//
// All three data sources are fetched in parallel; partial failures degrade
// gracefully (a row with no score still renders its assets count).

export function TargetsList() {
  const nav = useNavigate();
  const orgId = useAuthStore((s) => activeOrgId(s.me));

  const [targets, setTargets] = useState<TargetDTO[] | null>(null);
  const [inventory, setInventory] = useState<InventoryDTO | null>(null);
  const [scoresByTarget, setScoresByTarget] = useState<Record<string, ScanScoreDTO>>({});
  const [trendsByTarget, setTrendsByTarget] = useState<Record<string, number[]>>({});
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState("");

  useEffect(() => {
    if (!orgId) return;
    let cancelled = false;
    (async () => {
      try {
        const [tgts, inv, scores] = await Promise.all([
          api<TargetDTO[]>(`/orgs/${orgId}/targets`),
          api<InventoryDTO>(`/orgs/${orgId}/inventory`),
          api<ScanScoreDTO[]>(`/orgs/${orgId}/scores/latest`).catch(() => [] as ScanScoreDTO[]),
        ]);
        if (cancelled) return;
        setTargets(tgts);
        setInventory(inv);
        const scoreMap: Record<string, ScanScoreDTO> = {};
        for (const s of scores) scoreMap[s.target_id] = s;
        setScoresByTarget(scoreMap);
        // Trend: at most one fetch per scored target — parallel.
        const trends = await Promise.all(
          scores.map(async (s) => {
            try {
              const pts = await api<ScoreHistoryPointDTO[]>(
                `/orgs/${orgId}/targets/${s.target_id}/scores`,
              );
              return [s.target_id, pts.slice().reverse().map((p) => p.total)] as const;
            } catch {
              return [s.target_id, [s.total]] as const;
            }
          }),
        );
        if (!cancelled) setTrendsByTarget(Object.fromEntries(trends));
      } catch (e) {
        if (!cancelled) setError(e instanceof ApiError ? e.message : "Erreur de chargement");
      }
    })();
    return () => { cancelled = true; };
  }, [orgId]);

  // Join targets ⨝ inventory rows (keyed by target_id). A target appears
  // even if never scanned — its assets are empty, score is null.
  const rows = useMemo(() => {
    if (!targets) return null;
    const invByTarget = new Map<string, TargetAssetsDTO>();
    for (const t of inventory?.targets ?? []) invByTarget.set(t.target_id, t);
    return targets.map((t) => ({
      target: t,
      assets: invByTarget.get(t.id) ?? null,
      score: scoresByTarget[t.id] ?? null,
      trend: trendsByTarget[t.id] ?? null,
    }));
  }, [targets, inventory, scoresByTarget, trendsByTarget]);

  const filtered = useMemo(() => {
    if (!rows) return null;
    const q = filter.trim().toLowerCase();
    if (!q) return rows;
    return rows.filter((r) =>
      r.target.value.toLowerCase().includes(q) || r.target.type.toLowerCase().includes(q),
    );
  }, [rows, filter]);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Cibles</h1>
          <div className="page-subtitle">
            {targets === null
              ? "Chargement…"
              : `${targets.length} cible${targets.length > 1 ? "s" : ""} surveillée${targets.length > 1 ? "s" : ""}`}
          </div>
        </div>
        <div className="page-header-actions">
          <button className="btn primary" onClick={() => nav("/scans/new")}>
            <Icon name="plus" size={13} /> Nouvelle cible / scan
          </button>
        </div>
      </div>

      {error && (
        <div className="card" style={{ padding: 12, marginBottom: 14, color: "var(--danger)", fontSize: 13 }}>
          <Icon name="alert" size={13} /> {error}
        </div>
      )}

      <Card>
        <div style={{ padding: 10, borderBottom: "1px solid var(--border-subtle)", display: "flex", gap: 8 }}>
          <div style={{ position: "relative", flex: 1 }}>
            <Icon
              name="search"
              size={13}
              style={{ position: "absolute", left: 10, top: "50%", transform: "translateY(-50%)", color: "var(--text-faint)" }}
            />
            <input
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              placeholder="Filtrer par valeur ou type…"
              style={{
                width: "100%", padding: "7px 12px 7px 30px",
                background: "var(--surface)", border: "1px solid var(--border-subtle)",
                borderRadius: 6, color: "var(--text)", fontSize: 12.5, outline: "none",
              }}
            />
          </div>
        </div>

        {filtered === null ? (
          <div style={{ padding: 28, color: "var(--text-faint)", textAlign: "center" }}>Chargement…</div>
        ) : filtered.length === 0 ? (
          <div style={{ padding: 28, textAlign: "center" }}>
            <Icon name="target" size={24} className="faint" />
            <div style={{ fontSize: 14, fontWeight: 500, marginTop: 10 }}>
              {targets && targets.length === 0 ? "Aucune cible" : "Aucun résultat"}
            </div>
            <div className="faint" style={{ fontSize: 12, marginTop: 4 }}>
              {targets && targets.length === 0
                ? "Ajoute ta première cible lors d'un nouveau scan."
                : "Essaie une autre recherche."}
            </div>
            {targets && targets.length === 0 && (
              <button className="btn primary sm" style={{ marginTop: 14 }} onClick={() => nav("/scans/new")}>
                Lancer un scan
              </button>
            )}
          </div>
        ) : (
          <table className="tbl">
            <thead>
              <tr>
                <th>Cible</th>
                <th>Actifs détectés</th>
                <th style={{ width: 70 }}>Score</th>
                <th style={{ width: 120 }}>Évolution</th>
                <th>Dernier scan</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((row) => (
                <tr
                  key={row.target.id}
                  style={{ cursor: "pointer" }}
                  onClick={() => nav(`/targets/${row.target.id}`)}
                >
                  <td>
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <Pill>{row.target.type}</Pill>
                      <span className="mono" style={{ fontSize: 12.5 }}>{row.target.value}</span>
                    </div>
                  </td>
                  <td>
                    {row.assets ? (
                      <AssetsSummary assets={row.assets} />
                    ) : (
                      <span className="faint" style={{ fontSize: 11.5 }}>—</span>
                    )}
                  </td>
                  <td>
                    {row.score ? (
                      <span className="tabular" style={{ fontWeight: 600, color: scoreColor(row.score.total) }}>
                        {row.score.total}
                        <span style={{ fontSize: 10, fontWeight: 500, marginLeft: 4, color: scoreColor(row.score.total) }}>
                          {row.score.grade}
                        </span>
                      </span>
                    ) : (
                      <span className="faint" style={{ fontSize: 11.5 }}>—</span>
                    )}
                  </td>
                  <td>
                    {row.trend ? <ScoreTrend values={row.trend} width={100} height={22} /> : (
                      <span className="faint" style={{ fontSize: 11 }}>—</span>
                    )}
                  </td>
                  <td className="faint" style={{ fontSize: 11.5 }}>
                    {row.assets?.last_scan_at
                      ? relativeTime(row.assets.last_scan_at)
                      : <span style={{ color: "var(--warning)" }}>jamais scannée</span>}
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

function AssetsSummary({ assets }: { assets: TargetAssetsDTO }) {
  const parts: string[] = [];
  if (assets.ips.length > 0) parts.push(`${assets.ips.length} IP${assets.ips.length > 1 ? "s" : ""}`);
  if (assets.mail_servers.length > 0) parts.push(`${assets.mail_servers.length} MX`);
  if (assets.name_servers.length > 0) parts.push(`${assets.name_servers.length} NS`);
  if (assets.aliases.length > 0) parts.push(`${assets.aliases.length} CNAME`);
  if (assets.txt_records.length > 0) parts.push(`${assets.txt_records.length} TXT`);
  if (parts.length === 0) {
    return <span className="faint" style={{ fontSize: 11.5 }}>aucun actif détecté</span>;
  }
  return <span className="muted" style={{ fontSize: 11.5 }}>{parts.join(" · ")}</span>;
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
