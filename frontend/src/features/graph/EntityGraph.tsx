import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { Card } from "@/components/UI";
import { api, ApiError } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { activeOrgId } from "@/types/api";
import type { InventoryDTO, TargetAssetsDTO } from "@/types/api";
import {
  ForceGraph,
  type GraphEdgeInput,
  type GraphNodeInput,
} from "@/features/graph/ForceGraph";

// Maltego-style force-directed graph of one target's discovered assets.
//
// Why this stack:
//   - Custom force sim (~100 LOC, no deps) — see ./forceLayout.ts
//   - Interactive SVG with pan/zoom/drag — see ./ForceGraph.tsx
//   - Target selector on the left, info panel on the right
//
// Scales to ~50 nodes; beyond that we'd swap the O(n²) repulsion for
// Barnes-Hut. Today the DNS engine maxes out around 20 entities per target.

const ASSET_COLOR = {
  ip: "var(--human)",
  mx: "var(--success)",
  ns: "var(--text-faint)",
  cname: "var(--warning)",
  txt: "var(--ai)",
  subdomain: "#06b6d4", // cyan — visually distinct from other DNS-derived assets
} as const;

const ASSET_LABEL = {
  ip: "IPs",
  mx: "Mail (MX)",
  ns: "DNS (NS)",
  cname: "Alias (CNAME)",
  txt: "Politiques (TXT)",
  subdomain: "Sous-domaines",
} as const;

export function EntityGraph() {
  const nav = useNavigate();
  const orgId = useAuthStore((s) => activeOrgId(s.me));

  const [inventory, setInventory] = useState<InventoryDTO | null>(null);
  const [selectedTargetId, setSelectedTargetId] = useState<string | null>(null);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!orgId) return;
    let cancelled = false;
    (async () => {
      try {
        const inv = await api<InventoryDTO>(`/orgs/${orgId}/inventory`);
        if (cancelled) return;
        setInventory(inv);
        const withAssets = inv.targets.find((t) => totalAssetsCount(t) > 0);
        setSelectedTargetId((withAssets ?? inv.targets[0])?.target_id ?? null);
      } catch (e) {
        if (!cancelled) setError(e instanceof ApiError ? e.message : "Erreur de chargement");
      }
    })();
    return () => { cancelled = true; };
  }, [orgId]);

  const selectedTarget = useMemo(
    () => inventory?.targets.find((t) => t.target_id === selectedTargetId) ?? null,
    [inventory, selectedTargetId],
  );

  // Build {nodes, edges} for the force graph. Root node is the target,
  // every asset becomes a leaf node connected directly to the root.
  const { nodes, edges } = useMemo<{ nodes: GraphNodeInput[]; edges: GraphEdgeInput[] }>(() => {
    if (!selectedTarget) return { nodes: [], edges: [] };
    const ns: GraphNodeInput[] = [{
      id: "root",
      type: "root",
      label: selectedTarget.target_value,
      color: "var(--human)",
    }];
    const es: GraphEdgeInput[] = [];
    const push = (
      kind: keyof typeof ASSET_COLOR,
      idPrefix: string,
      items: { label: string; weight?: number }[],
    ) => {
      items.forEach((it, i) => {
        const id = `${idPrefix}-${i}`;
        ns.push({
          id,
          type: kind,
          label: it.label,
          color: ASSET_COLOR[kind],
          weight: it.weight,
        });
        es.push({ source: "root", target: id, color: ASSET_COLOR[kind] });
      });
    };
    push("ip", "ip", selectedTarget.ips.map((i) => ({ label: i.value })));
    push("mx", "mx", selectedTarget.mail_servers.map((m) => ({
      label: m.priority != null ? `${m.priority} · ${m.value}` : m.value,
    })));
    push("ns", "ns", selectedTarget.name_servers.map((n) => ({ label: n.value })));
    push("cname", "cname", selectedTarget.aliases.map((c) => ({ label: c.value })));
    push("txt", "txt", selectedTarget.txt_records.map((t) => ({ label: t.kind.toUpperCase() })));
    // Subdomains: weight slightly larger when ≥ 2 sources confirm them — the
    // visual makes the concordance pattern obvious at a glance.
    push("subdomain", "sub", (selectedTarget.subdomains ?? []).map((s) => ({
      label: s.value,
      weight: s.sources.length >= 2 ? 1.6 : 1,
    })));
    return { nodes: ns, edges: es };
  }, [selectedTarget]);

  // Whatever node the user clicked on — for the right-side info panel.
  const selectedNode = useMemo(
    () => nodes.find((n) => n.id === selectedNodeId) ?? null,
    [nodes, selectedNodeId],
  );

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Graphe d'entités</h1>
          <div className="page-subtitle">
            Vue dynamique des actifs liés à une cible — basée sur le dernier scan DNS
          </div>
        </div>
        <div className="page-header-actions">
          {selectedTargetId && (
            <button className="btn" onClick={() => nav(`/targets/${selectedTargetId}`)}>
              <Icon name="target" size={13} /> Détail cible
            </button>
          )}
          <button className="btn primary" onClick={() => nav("/scans/new")}>
            <Icon name="plus" size={13} /> Scanner une cible
          </button>
        </div>
      </div>

      {error && (
        <div className="card" style={{ padding: 12, marginBottom: 14, color: "var(--danger)", fontSize: 13 }}>
          <Icon name="alert" size={13} /> {error}
        </div>
      )}

      <div style={{ display: "grid", gridTemplateColumns: "220px 1fr 260px", gap: 14 }}>
        {/* Left: target picker */}
        <Card title="Cibles">
          <div style={{ padding: 6 }}>
            {inventory === null ? (
              <div style={{ padding: 14, fontSize: 12 }} className="faint">Chargement…</div>
            ) : inventory.targets.length === 0 ? (
              <div style={{ padding: 14, fontSize: 12 }} className="faint">
                Aucune cible. Ajoute-en lors d'un scan.
              </div>
            ) : (
              inventory.targets.map((t) => {
                const count = totalAssetsCount(t);
                const active = t.target_id === selectedTargetId;
                return (
                  <button
                    key={t.target_id}
                    onClick={() => { setSelectedTargetId(t.target_id); setSelectedNodeId(null); }}
                    style={{
                      width: "100%", textAlign: "left",
                      padding: "10px 12px",
                      background: active ? "var(--human-bg)" : "transparent",
                      border: "none", borderRadius: 6, cursor: "pointer",
                      color: "var(--text)", marginBottom: 2,
                    }}
                  >
                    <div className="mono" style={{ fontSize: 12, fontWeight: active ? 600 : 400 }}>
                      {t.target_value}
                    </div>
                    <div className="faint" style={{ fontSize: 10.5, marginTop: 2 }}>
                      {count} actif{count > 1 ? "s" : ""}
                      {!t.last_scan_at && " · jamais scannée"}
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </Card>

        {/* Center: the force graph */}
        <Card>
          <div style={{ padding: 12 }}>
            {selectedTarget === null ? (
              <EmptyGraph message="Sélectionne une cible pour afficher son graphe." />
            ) : nodes.length <= 1 ? (
              <EmptyGraph
                message={selectedTarget.last_scan_at
                  ? "Le dernier scan n'a retourné aucun actif graphable."
                  : "Cette cible n'a pas encore été scannée."}
                cta={!selectedTarget.last_scan_at ? {
                  label: "Lancer un scan", onClick: () => nav("/scans/new"),
                } : undefined}
              />
            ) : (
              <ForceGraph
                nodes={nodes}
                edges={edges}
                onSelect={setSelectedNodeId}
              />
            )}
          </div>
        </Card>

        {/* Right: legend + selected node detail */}
        <div>
          <Card title="Légende">
            <div style={{ padding: 14 }}>
              {Object.entries(ASSET_LABEL).map(([key, label]) => (
                <div
                  key={key}
                  style={{ display: "flex", alignItems: "center", gap: 8, padding: "5px 0" }}
                >
                  <span
                    style={{
                      width: 10, height: 10, borderRadius: 5,
                      background: ASSET_COLOR[key as keyof typeof ASSET_COLOR],
                    }}
                  />
                  <span style={{ fontSize: 12 }}>{label}</span>
                </div>
              ))}
            </div>
          </Card>

          {selectedNode && (
            <Card title="Nœud sélectionné" style={{ marginTop: 14 }}>
              <div style={{ padding: 14, fontSize: 12 }}>
                <Row label="Type" value={selectedNode.type} />
                <Row label="Valeur" value={selectedNode.label} mono />
              </div>
            </Card>
          )}

          {selectedTarget && (
            <Card title="Résumé" style={{ marginTop: 14 }}>
              <div style={{ padding: 14, fontSize: 12 }}>
                <Row label="Cible" value={selectedTarget.target_value} mono />
                <Row label="IPs" value={String(selectedTarget.ips.length)} />
                <Row label="MX" value={String(selectedTarget.mail_servers.length)} />
                <Row label="NS" value={String(selectedTarget.name_servers.length)} />
                <Row label="CNAME" value={String(selectedTarget.aliases.length)} />
                <Row label="TXT" value={String(selectedTarget.txt_records.length)} />
                {selectedTarget.last_scan_at && (
                  <Row label="Dernier scan" value={relativeTime(selectedTarget.last_scan_at)} />
                )}
              </div>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}

// ---- helpers --------------------------------------------------------------

function EmptyGraph({ message, cta }: { message: string; cta?: { label: string; onClick: () => void } }) {
  return (
    <div style={{ padding: 80, textAlign: "center" }}>
      <Icon name="graph" size={28} className="faint" />
      <div style={{ fontSize: 13, marginTop: 10 }}>{message}</div>
      {cta && (
        <button className="btn primary sm" style={{ marginTop: 14 }} onClick={cta.onClick}>
          {cta.label}
        </button>
      )}
    </div>
  );
}

function Row({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div style={{ display: "flex", justifyContent: "space-between", padding: "4px 0" }}>
      <span className="muted">{label}</span>
      <span className={mono ? "mono" : ""} style={{ wordBreak: "break-all", textAlign: "right" }}>
        {value}
      </span>
    </div>
  );
}

function totalAssetsCount(t: TargetAssetsDTO): number {
  return t.ips.length + t.mail_servers.length + t.name_servers.length
    + t.aliases.length + t.txt_records.length;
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
  return `il y a ${d} j`;
}
