import { useEffect, useMemo, useState } from "react";
import { Icon, type IconName } from "@/components/Icon";
import { Pill, AiBadge } from "@/components/UI";
import { useApp } from "@/lib/AppContext";
import {
  fetchEngines,
  fetchFamilies,
  mergeCatalog,
  type FamilyCard,
  type PlannedEngine,
} from "@/lib/catalog";
import type { EngineDTO } from "@/types/api";

// Honest, real-time view of the engine catalog:
//   • GET /families and /engines drive the page entirely
//   • Engines actually shipped are expandable, show tools/schema/sample
//   • Planned engines (no backend yet) are dimmed + badged "Bientôt"
// This page is the source of truth users go to when they wonder "what can
// OSINTIA actually scan today?" — so it must never lie.

export function OsintFramework() {
  const app = useApp();
  const isEn = app.lang === "en";

  const [families, setFamilies] = useState<FamilyCard[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [activeFamily, setActiveFamily] = useState("all");
  const [expanded, setExpanded] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [fams, engs] = await Promise.all([fetchFamilies(), fetchEngines()]);
        if (cancelled) return;
        setFamilies(mergeCatalog(fams, engs));
      } catch (e) {
        if (!cancelled) {
          setLoadError(
            isEn
              ? "Could not load engine catalog. Showing roadmap only."
              : "Impossible de charger le catalogue. Roadmap affichée seule.",
          );
          // Fall back to the planned-only catalogue so the page still renders.
          setFamilies(mergeCatalog([], []));
        }
      }
    })();
    return () => { cancelled = true; };
  }, [isEn]);

  // Flatten for filtering. Each entry knows whether it's `available` (DTO)
  // or `planned` (PlannedEngine).
  const entries = useMemo(() => {
    if (!families) return [];
    type Entry = {
      key: string;
      family: FamilyCard;
      available: EngineDTO | null;
      planned: PlannedEngine | null;
    };
    const out: Entry[] = [];
    for (const fam of families) {
      for (const e of fam.available_engines) {
        out.push({ key: `a:${fam.slug}:${e.slug}`, family: fam, available: e, planned: null });
      }
      for (const p of fam.planned_engines) {
        out.push({ key: `p:${fam.slug}:${p.slug}`, family: fam, available: null, planned: p });
      }
    }
    return out;
  }, [families]);

  const filtered = entries.filter((e) => {
    if (activeFamily !== "all" && e.family.slug !== activeFamily) return false;
    if (!search) return true;
    const hay = e.available
      ? `${e.available.name} ${e.available.tools.map((t) => t.name).join(" ")}`
      : `${e.planned?.name ?? ""} ${(e.planned?.tool_names ?? []).join(" ")}`;
    return hay.toLowerCase().includes(search.toLowerCase());
  });

  const availableCount = entries.filter((e) => e.available).length;
  const plannedCount = entries.filter((e) => e.planned).length;
  const uniqueSources = new Set<string>();
  for (const e of entries) {
    if (e.available) for (const t of e.available.tools) uniqueSources.add(t.slug);
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="faint" style={{ fontSize: 12, marginBottom: 4 }}>
            {isEn ? "Knowledge base" : "Base de connaissances"}
          </div>
          <h1 className="page-title" style={{ display: "flex", alignItems: "center", gap: 10 }}>
            OSINT Framework
            <Pill variant="success" dot>
              {availableCount} {isEn ? "live" : "actifs"}
            </Pill>
            {plannedCount > 0 && (
              <Pill>
                +{plannedCount} {isEn ? "planned" : "à venir"}
              </Pill>
            )}
          </h1>
          <div className="page-subtitle">
            {isEn
              ? "Live catalog. Engines marked “coming soon” are on the roadmap — only available engines can be launched today."
              : "Catalogue temps réel. Les moteurs « bientôt » sont planifiés — seuls les actifs peuvent être lancés aujourd'hui."}
          </div>
        </div>
      </div>

      {loadError && (
        <div className="card" style={{ padding: 12, marginBottom: 14, color: "var(--warning)", fontSize: 13 }}>
          <Icon name="alert" size={13} /> {loadError}
        </div>
      )}

      <div className="stat-grid" style={{ marginBottom: 18 }}>
        <FrameworkStat label={isEn ? "Active engines" : "Moteurs actifs"} value={String(availableCount)} />
        <FrameworkStat label={isEn ? "Planned engines" : "Moteurs planifiés"} value={String(plannedCount)} />
        <FrameworkStat label={isEn ? "Unique tools" : "Outils uniques"} value={String(uniqueSources.size)} />
        <FrameworkStat label={isEn ? "AI-augmented" : "IA-augmentés"} value="100%" ai />
      </div>

      <div
        className="card"
        style={{ padding: 14, marginBottom: 14, display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}
      >
        <div style={{ position: "relative", flex: 1, minWidth: 240 }}>
          <Icon
            name="search"
            size={13}
            style={{ position: "absolute", left: 10, top: "50%", transform: "translateY(-50%)", color: "var(--text-faint)" }}
          />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={
              isEn
                ? "Search by engine name or tool (DoH, crt.sh…)"
                : "Rechercher par moteur ou outil (DoH, crt.sh…)"
            }
            style={{
              width: "100%", padding: "8px 12px 8px 32px",
              background: "var(--surface)", border: "1px solid var(--border-subtle)",
              borderRadius: 8, color: "var(--text)", fontSize: 13, outline: "none",
            }}
          />
        </div>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
          <button onClick={() => setActiveFamily("all")} className={`btn sm ${activeFamily === "all" ? "primary" : ""}`}>
            {isEn ? "All" : "Tout"}
            <span className="faint" style={{ marginLeft: 4 }}>{entries.length}</span>
          </button>
          {(families ?? []).map((fam) => (
            <button
              key={fam.slug}
              onClick={() => setActiveFamily(fam.slug)}
              className={`btn sm ${activeFamily === fam.slug ? "primary" : ""}`}
            >
              <Icon name={fam.icon as IconName} size={11} />
              {fam.name}
              <span className="faint" style={{ marginLeft: 4 }}>{fam.total_engines}</span>
            </button>
          ))}
        </div>
      </div>

      <div className="faint" style={{ fontSize: 12, marginBottom: 10 }}>
        {filtered.length} {isEn ? "engines shown" : "moteurs affichés"}
        {search && (
          <>
            {" "}· {isEn ? "filtered by" : "filtre :"}{" "}
            <span className="mono" style={{ color: "var(--ai)" }}>"{search}"</span>
          </>
        )}
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1fr", gap: 8 }}>
        {families === null ? (
          <div className="card" style={{ padding: 18, fontSize: 13, color: "var(--text-faint)" }}>
            {isEn ? "Loading…" : "Chargement…"}
          </div>
        ) : filtered.length === 0 ? (
          <div className="card" style={{ padding: 18, fontSize: 13, color: "var(--text-faint)" }}>
            {isEn ? "No engine matches." : "Aucun moteur ne correspond."}
          </div>
        ) : (
          filtered.map((entry) =>
            entry.available ? (
              <AvailableEngineCard
                key={entry.key}
                engine={entry.available}
                family={entry.family}
                isOpen={expanded === entry.key}
                onToggle={() => setExpanded(expanded === entry.key ? null : entry.key)}
                isEn={isEn}
              />
            ) : (
              <PlannedEngineCard
                key={entry.key}
                planned={entry.planned!}
                family={entry.family}
                isEn={isEn}
              />
            ),
          )
        )}
      </div>

      <div
        style={{
          marginTop: 24, padding: 14, background: "var(--surface)", borderRadius: 8,
          fontSize: 12, color: "var(--text-faint)", display: "flex", gap: 8,
        }}
      >
        <Icon name="lock" size={13} style={{ marginTop: 2, flexShrink: 0 }} />
        <div>
          {isEn ? (
            <>
              Every engine in this catalog is <b>passive only</b>. No active scan, no probe traffic to the target.
              New engines roll out engine-by-engine — we only ship one when its tools concord and the AI layer is wired.
            </>
          ) : (
            <>
              Tous les moteurs sont <b>passifs uniquement</b>. Aucun scan actif, aucun trafic vers la cible.
              Les nouveaux moteurs sont livrés un par un — uniquement quand leurs outils sont concordants et l'IA branchée.
            </>
          )}
        </div>
      </div>
    </div>
  );
}

// ---- Stat tile (unchanged) -------------------------------------------------

function FrameworkStat({ label, value, ai }: { label: string; value: string; ai?: boolean }) {
  return (
    <div className={`stat ${ai ? "ai-glow" : ""}`}>
      <div className="stat-label">
        {label} {ai && <AiBadge style={{ verticalAlign: "middle", marginLeft: 4 }} />}
      </div>
      <div className="stat-value">{value}</div>
    </div>
  );
}

// ---- Available engine: expandable, real metadata ---------------------------

interface AvailableProps {
  engine: EngineDTO;
  family: FamilyCard;
  isOpen: boolean;
  onToggle: () => void;
  isEn: boolean;
}

function AvailableEngineCard({ engine, family, isOpen, onToggle, isEn }: AvailableProps) {
  return (
    <div className={`fw-engine ${isOpen ? "fw-open" : ""}`}>
      <div className="fw-engine-head" onClick={onToggle}>
        <div className="fw-engine-icon">
          <Icon name={family.icon as IconName} size={16} />
        </div>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            <span style={{ fontWeight: 600, fontSize: 14, letterSpacing: "-0.01em" }}>{engine.name}</span>
            <Pill>{family.name}</Pill>
            <Pill variant={engine.status === "stable" ? "success" : "warning"} dot>
              {engine.status}
            </Pill>
            {engine.passive_only && (
              <Pill>
                <Icon name="lock" size={9} /> {isEn ? "passive" : "passif"}
              </Pill>
            )}
            <span className="mono faint" style={{ fontSize: 10.5 }}>v{engine.version}</span>
          </div>
          <div className="faint" style={{ fontSize: 12, marginTop: 4 }}>
            {engine.description ?? (isEn ? "No description." : "Aucune description.")}
          </div>
        </div>
        <div className="fw-engine-meta">
          <div>
            <span className="faint" style={{ fontSize: 10.5, textTransform: "uppercase", letterSpacing: "0.05em" }}>
              {isEn ? "Tools" : "Outils"}
            </span>
            <div className="tabular" style={{ fontSize: 14, fontWeight: 600 }}>{engine.tools.length}</div>
          </div>
          <div>
            <span className="faint" style={{ fontSize: 10.5, textTransform: "uppercase", letterSpacing: "0.05em" }}>
              {isEn ? "Targets" : "Cibles"}
            </span>
            <div className="tabular" style={{ fontSize: 11, fontWeight: 500 }}>
              {engine.target_types.join(", ") || "—"}
            </div>
          </div>
          <Icon
            name="chev-down"
            size={14}
            style={{ color: "var(--text-muted)", transition: "transform 0.2s", transform: isOpen ? "rotate(180deg)" : "" }}
          />
        </div>
      </div>

      {isOpen && (
        <div className="fw-engine-body">
          <div style={{ marginBottom: 14 }}>
            <div className="fw-label">{isEn ? "Tools shipped" : "Outils embarqués"}</div>
            <div style={{ display: "grid", gap: 10 }}>
              {engine.tools.map((t) => <ToolCard key={t.slug} tool={t} isEn={isEn} />)}
            </div>
          </div>

          <div>
            <div className="fw-label">{isEn ? "Output schema (JSON Schema)" : "Schéma de sortie (JSON Schema)"}</div>
            <pre className="fw-schema">
              {JSON.stringify(engine.output_schema, null, 2)}
            </pre>
          </div>
        </div>
      )}
    </div>
  );
}

// ---- Rich tool card — full transparency for each upstream source ---------

function ToolCard({ tool, isEn }: { tool: import("@/types/api").ToolMetaDTO; isEn: boolean }) {
  const status = (tool.maintenance_status ?? "active").toLowerCase();
  const statusVariant: "success" | "warning" | "default" =
    status === "active" ? "success"
      : status === "maintenance" ? "warning"
        : status === "deprecated" ? "warning"
          : "default";

  return (
    <div
      style={{
        border: "1px solid var(--border-subtle)", borderRadius: 8, padding: 12,
        background: "var(--surface)",
      }}
    >
      {/* Header row: name + key badges */}
      <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap", marginBottom: 8 }}>
        <span style={{ fontWeight: 600, fontSize: 13 }}>{tool.name}</span>
        <span className="faint" style={{ fontSize: 11 }}>par {tool.publisher}</span>
        <div style={{ marginLeft: "auto", display: "flex", gap: 4, flexWrap: "wrap" }}>
          <Pill variant={statusVariant} dot>
            {labelStatus(status, isEn)}
          </Pill>
          {tool.passive && <Pill><Icon name="lock" size={9} /> {isEn ? "passive" : "passif"}</Pill>}
          {tool.free && <Pill variant="success">{isEn ? "free" : "gratuit"}</Pill>}
        </div>
      </div>

      {/* Description */}
      {tool.description ? (
        <div style={{ fontSize: 12.5, lineHeight: 1.55, marginBottom: 10 }}>
          {tool.description}
        </div>
      ) : (
        <div className="faint" style={{ fontSize: 12, marginBottom: 10, fontStyle: "italic" }}>
          {isEn ? "No description provided." : "Aucune description renseignée."}
        </div>
      )}

      {/* Meta grid: 4 cells */}
      <div
        style={{
          display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))",
          gap: 8, marginBottom: 8,
        }}
      >
        <MetaCell
          label={isEn ? "Last update" : "Dernière mise à jour"}
          value={tool.last_update ? formatDate(tool.last_update, isEn) : "—"}
        />
        <MetaCell
          label={isEn ? "License" : "Licence"}
          value={tool.license ?? "—"}
        />
        <MetaCell
          label={isEn ? "Slug" : "Identifiant"}
          value={tool.slug}
          mono
        />
        <MetaCell
          label={isEn ? "Maintained" : "Maintenu"}
          value={status === "active" ? (isEn ? "yes" : "oui") : status === "deprecated" ? (isEn ? "no" : "non") : (isEn ? "partial" : "partiel")}
        />
      </div>

      {/* Links */}
      {(tool.homepage_url || tool.repository_url) && (
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {tool.homepage_url && (
            <a
              href={tool.homepage_url}
              target="_blank"
              rel="noopener noreferrer"
              className="btn sm"
              style={{ textDecoration: "none" }}
            >
              <Icon name="globe" size={11} /> {isEn ? "Docs / homepage" : "Documentation"}
              <Icon name="external" size={10} />
            </a>
          )}
          {tool.repository_url && (
            <a
              href={tool.repository_url}
              target="_blank"
              rel="noopener noreferrer"
              className="btn sm"
              style={{ textDecoration: "none" }}
            >
              <Icon name="cmd" size={11} /> {repoLabel(tool.repository_url, isEn)}
              <Icon name="external" size={10} />
            </a>
          )}
        </div>
      )}
    </div>
  );
}

function MetaCell({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div>
      <div
        className="faint"
        style={{ fontSize: 10, textTransform: "uppercase", letterSpacing: "0.05em", marginBottom: 2 }}
      >
        {label}
      </div>
      <div className={mono ? "mono" : ""} style={{ fontSize: 12 }}>{value}</div>
    </div>
  );
}

function labelStatus(status: string, isEn: boolean): string {
  if (status === "active") return isEn ? "active" : "actif";
  if (status === "maintenance") return isEn ? "maintenance" : "maintenance";
  if (status === "deprecated") return isEn ? "deprecated" : "obsolète";
  return status;
}

function repoLabel(url: string, isEn: boolean): string {
  const host = (() => { try { return new URL(url).hostname; } catch { return ""; } })();
  if (host.includes("github")) return "GitHub";
  if (host.includes("gitlab")) return "GitLab";
  return isEn ? "Source" : "Code source";
}

function formatDate(iso: string, isEn: boolean): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso; // keep raw if not parseable
  return d.toLocaleDateString(isEn ? "en-GB" : "fr-FR", {
    year: "numeric", month: "short", day: "numeric",
  });
}

// ---- Planned engine: dimmed, not expandable --------------------------------

function PlannedEngineCard({
  planned, family, isEn,
}: { planned: PlannedEngine; family: FamilyCard; isEn: boolean }) {
  return (
    <div className="fw-engine" style={{ opacity: 0.55, cursor: "default" }}>
      <div className="fw-engine-head" style={{ cursor: "default" }}>
        <div className="fw-engine-icon">
          <Icon name={family.icon as IconName} size={16} />
        </div>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            <span style={{ fontWeight: 600, fontSize: 14, letterSpacing: "-0.01em" }}>{planned.name}</span>
            <Pill>{family.name}</Pill>
            <Pill variant="default">
              <Icon name="history" size={9} /> {isEn ? "coming soon" : "bientôt"}
            </Pill>
          </div>
          <div className="faint" style={{ fontSize: 12, marginTop: 4 }}>
            {isEn ? planned.description_en : planned.description_fr}
          </div>
        </div>
        <div className="fw-engine-meta">
          <div>
            <span className="faint" style={{ fontSize: 10.5, textTransform: "uppercase", letterSpacing: "0.05em" }}>
              {isEn ? "Planned tools" : "Outils prévus"}
            </span>
            <div className="tabular" style={{ fontSize: 14, fontWeight: 600 }}>{planned.tool_names.length}</div>
          </div>
          <div>
            <span className="faint" style={{ fontSize: 10.5, textTransform: "uppercase", letterSpacing: "0.05em" }}>
              {isEn ? "Targets" : "Cibles"}
            </span>
            <div className="tabular" style={{ fontSize: 11, fontWeight: 500 }}>
              {planned.target_types.join(", ") || "—"}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
