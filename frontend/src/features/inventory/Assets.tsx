import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { Card, Pill } from "@/components/UI";
import { api, ApiError } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { activeOrgId } from "@/types/api";
import type { InventoryDTO } from "@/types/api";

// Flat inventory view: every asset across every target, filterable by kind.
// Mirrors what an analyst needs when answering "what IPs do we own?",
// "which orgs do our targets share a mail server with?", etc.
//
// Single backend call: GET /orgs/{id}/inventory returns all targets+assets
// in one shot. We then flatten in-memory for the table.

type Kind = "all" | "ip" | "mx" | "ns" | "cname" | "txt" | "subdomain";

interface Row {
  kind: Exclude<Kind, "all">;
  value: string;
  meta: string; // secondary info shown after the value (priority, TTL, parsed…)
  target_value: string;
  target_id: string;
}

export function Assets() {
  const nav = useNavigate();
  const orgId = useAuthStore((s) => activeOrgId(s.me));

  const [inventory, setInventory] = useState<InventoryDTO | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [kind, setKind] = useState<Kind>("all");
  const [search, setSearch] = useState("");

  useEffect(() => {
    if (!orgId) return;
    let cancelled = false;
    (async () => {
      try {
        const inv = await api<InventoryDTO>(`/orgs/${orgId}/inventory`);
        if (!cancelled) setInventory(inv);
      } catch (e) {
        if (!cancelled) setError(e instanceof ApiError ? e.message : "Erreur de chargement");
      }
    })();
    return () => { cancelled = true; };
  }, [orgId]);

  const rows = useMemo<Row[]>(() => {
    if (!inventory) return [];
    const out: Row[] = [];
    for (const t of inventory.targets) {
      for (const ip of t.ips) {
        out.push({
          kind: "ip", value: ip.value,
          meta: `IPv${ip.version}${ip.ttl != null ? ` · TTL ${ip.ttl}s` : ""}`,
          target_value: t.target_value, target_id: t.target_id,
        });
      }
      for (const mx of t.mail_servers) {
        out.push({
          kind: "mx", value: mx.value,
          meta: mx.priority != null ? `priorité ${mx.priority}` : "—",
          target_value: t.target_value, target_id: t.target_id,
        });
      }
      for (const ns of t.name_servers) {
        out.push({
          kind: "ns", value: ns.value,
          meta: ns.ttl != null ? `TTL ${ns.ttl}s` : "—",
          target_value: t.target_value, target_id: t.target_id,
        });
      }
      for (const cn of t.aliases) {
        out.push({
          kind: "cname", value: cn.value,
          meta: cn.ttl != null ? `TTL ${cn.ttl}s` : "—",
          target_value: t.target_value, target_id: t.target_id,
        });
      }
      for (const tx of t.txt_records) {
        out.push({
          kind: "txt", value: tx.kind.toUpperCase(),
          meta: tx.raw,
          target_value: t.target_value, target_id: t.target_id,
        });
      }
      for (const sd of (t.subdomains ?? [])) {
        const confidence = sd.sources.length >= 2
          ? `confirmé ${sd.sources.length} sources`
          : sd.sources.length === 1
            ? `source unique : ${sd.sources[0]}`
            : "non confirmé";
        out.push({
          kind: "subdomain",
          value: sd.value,
          meta: sd.wildcard ? `wildcard · ${confidence}` : confidence,
          target_value: t.target_value, target_id: t.target_id,
        });
      }
    }
    return out;
  }, [inventory]);

  const counts = useMemo(() => {
    const c = { all: rows.length, ip: 0, mx: 0, ns: 0, cname: 0, txt: 0, subdomain: 0 };
    for (const r of rows) c[r.kind] += 1;
    return c;
  }, [rows]);

  const filtered = useMemo(() => {
    let f = kind === "all" ? rows : rows.filter((r) => r.kind === kind);
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      f = f.filter((r) =>
        r.value.toLowerCase().includes(q) ||
        r.target_value.toLowerCase().includes(q) ||
        r.meta.toLowerCase().includes(q),
      );
    }
    return f;
  }, [rows, kind, search]);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Inventaire</h1>
          <div className="page-subtitle">
            {inventory === null
              ? "Chargement…"
              : `${rows.length} actif${rows.length > 1 ? "s" : ""} découvert${rows.length > 1 ? "s" : ""} sur ${inventory.targets.length} cible${inventory.targets.length > 1 ? "s" : ""}`}
          </div>
        </div>
        <div className="page-header-actions">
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

      <div
        className="card"
        style={{ padding: 10, marginBottom: 14, display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}
      >
        <FilterChip label="Tous" count={counts.all} active={kind === "all"} onClick={() => setKind("all")} />
        <FilterChip label="IPs" count={counts.ip} active={kind === "ip"} onClick={() => setKind("ip")} />
        <FilterChip label="Mail (MX)" count={counts.mx} active={kind === "mx"} onClick={() => setKind("mx")} />
        <FilterChip label="DNS (NS)" count={counts.ns} active={kind === "ns"} onClick={() => setKind("ns")} />
        <FilterChip label="Alias (CNAME)" count={counts.cname} active={kind === "cname"} onClick={() => setKind("cname")} />
        <FilterChip label="Politiques (TXT)" count={counts.txt} active={kind === "txt"} onClick={() => setKind("txt")} />
        <FilterChip label="Sous-domaines" count={counts.subdomain} active={kind === "subdomain"} onClick={() => setKind("subdomain")} />
        <div style={{ flex: 1, minWidth: 200, position: "relative" }}>
          <Icon
            name="search"
            size={13}
            style={{ position: "absolute", left: 10, top: "50%", transform: "translateY(-50%)", color: "var(--text-faint)" }}
          />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filtrer par valeur / cible…"
            style={{
              width: "100%", padding: "7px 12px 7px 30px",
              background: "var(--surface)", border: "1px solid var(--border-subtle)",
              borderRadius: 6, color: "var(--text)", fontSize: 12.5, outline: "none",
            }}
          />
        </div>
      </div>

      <Card title={`${filtered.length} entrée${filtered.length > 1 ? "s" : ""}`}>
        {inventory === null ? (
          <div style={{ padding: 28, color: "var(--text-faint)", textAlign: "center" }}>Chargement…</div>
        ) : rows.length === 0 ? (
          <EmptyState
            title={inventory.targets.length === 0 ? "Aucune cible" : "Aucun actif découvert"}
            hint={inventory.targets.length === 0
              ? "Ajoute ta première cible lors d'un nouveau scan."
              : "Lance un scan DNS pour découvrir les actifs (IPs, serveurs mail, etc.)."}
            ctaLabel="Lancer un scan"
            onCta={() => nav("/scans/new")}
          />
        ) : filtered.length === 0 ? (
          <EmptyState title="Aucun résultat" hint="Modifie le filtre ou la recherche." />
        ) : (
          <table className="tbl">
            <thead>
              <tr>
                <th>Type</th>
                <th>Valeur</th>
                <th>Détail</th>
                <th>Cible source</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((r, i) => (
                <tr
                  key={`${r.target_id}-${r.kind}-${r.value}-${i}`}
                  onClick={() => nav(`/targets/${r.target_id}`)}
                  style={{ cursor: "pointer" }}
                >
                  <td><Pill variant={kindVariant(r.kind)}>{kindLabel(r.kind)}</Pill></td>
                  <td className="mono" style={{ fontSize: 12.5, wordBreak: "break-all" }}>{r.value}</td>
                  <td className="muted" style={{ fontSize: 12, wordBreak: "break-all" }}>{r.meta}</td>
                  <td className="mono" style={{ fontSize: 11.5 }}>{r.target_value}</td>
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

function FilterChip({
  label, count, active, onClick,
}: { label: string; count: number; active: boolean; onClick: () => void }) {
  return (
    <button
      className={`btn sm ${active ? "primary" : ""}`}
      onClick={onClick}
      style={{ display: "flex", alignItems: "center", gap: 6 }}
    >
      {label}
      <span className="faint" style={{ marginLeft: 2 }}>{count}</span>
    </button>
  );
}

function EmptyState({
  title, hint, ctaLabel, onCta,
}: { title: string; hint: string; ctaLabel?: string; onCta?: () => void }) {
  return (
    <div style={{ padding: 28, textAlign: "center" }}>
      <Icon name="assets" size={24} className="faint" />
      <div style={{ fontSize: 14, fontWeight: 500, marginTop: 10 }}>{title}</div>
      <div className="faint" style={{ fontSize: 12, marginTop: 4 }}>{hint}</div>
      {ctaLabel && onCta && (
        <button className="btn primary sm" style={{ marginTop: 14 }} onClick={onCta}>
          {ctaLabel}
        </button>
      )}
    </div>
  );
}

function kindLabel(k: Exclude<Kind, "all">): string {
  switch (k) {
    case "ip": return "IP";
    case "mx": return "MX";
    case "ns": return "NS";
    case "cname": return "CNAME";
    case "txt": return "TXT";
    case "subdomain": return "SUB";
  }
}

function kindVariant(k: Exclude<Kind, "all">): "human" | "success" | "warning" | "ai" | "default" {
  switch (k) {
    case "ip": return "human";
    case "mx": return "success";
    case "ns": return "default";
    case "cname": return "warning";
    case "txt": return "ai";
    case "subdomain": return "success";
  }
}
