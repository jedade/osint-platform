import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { Card, Pill } from "@/components/UI";
import { api, ApiError } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { fetchEngines } from "@/lib/catalog";
import { activeOrgId } from "@/types/api";
import type {
  EngineDTO,
  ScanCreatedDTO,
  ScanCreateRequest,
  TargetDTO,
} from "@/types/api";

// Launches a real scan against the orchestrator:
//   1. Load org's available engines (only real ones — no roadmap)
//   2. Pick or create a target (domain | ip | email | org | person)
//   3. Filter engines compatible with the chosen target type
//   4. POST /orgs/{org_id}/scans → navigate to /scans/{id}

const TARGET_TYPES: { value: string; label: string; placeholder: string }[] = [
  { value: "domain", label: "Domaine", placeholder: "acme.com" },
  { value: "ip", label: "IP", placeholder: "203.0.113.10" },
  { value: "email", label: "Email", placeholder: "user@acme.com" },
  { value: "org", label: "Organisation", placeholder: "Acme Corp" },
  { value: "person", label: "Personne", placeholder: "Jane Doe" },
];

export function LaunchScan() {
  const nav = useNavigate();
  const orgId = useAuthStore((s) => activeOrgId(s.me));

  const [engines, setEngines] = useState<EngineDTO[] | null>(null);
  const [targets, setTargets] = useState<TargetDTO[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  // Target form: existing pick OR new (type+value).
  const [targetMode, setTargetMode] = useState<"pick" | "new">("new");
  const [selectedTargetId, setSelectedTargetId] = useState<string>("");
  const [newTargetType, setNewTargetType] = useState("domain");
  const [newTargetValue, setNewTargetValue] = useState("");

  const [selectedEngines, setSelectedEngines] = useState<Record<string, boolean>>({});
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!orgId) return;
    let cancelled = false;
    (async () => {
      try {
        const [engs, tgts] = await Promise.all([
          fetchEngines(),
          api<TargetDTO[]>(`/orgs/${orgId}/targets`),
        ]);
        if (cancelled) return;
        setEngines(engs);
        setTargets(tgts);
        // Default: tout sélectionner par défaut (1 seul moteur aujourd'hui)
        const sel: Record<string, boolean> = {};
        for (const e of engs) sel[e.slug] = true;
        setSelectedEngines(sel);
        // Si l'org a déjà des cibles, basculer en mode "pick"
        if (tgts.length > 0) {
          setTargetMode("pick");
          setSelectedTargetId(tgts[0].id);
        }
      } catch (e) {
        if (!cancelled) {
          setLoadError(
            e instanceof ApiError
              ? e.message
              : "Impossible de charger le catalogue de moteurs.",
          );
        }
      }
    })();
    return () => { cancelled = true; };
  }, [orgId]);

  // Determine the effective target type to filter engines by.
  const effectiveTargetType = useMemo(() => {
    if (targetMode === "new") return newTargetType;
    const t = targets?.find((x) => x.id === selectedTargetId);
    return t?.type ?? null;
  }, [targetMode, newTargetType, selectedTargetId, targets]);

  // Engines compatible with this target type.
  const compatibleEngines = useMemo(() => {
    if (!engines || !effectiveTargetType) return [];
    return engines.filter((e) => e.target_types.includes(effectiveTargetType));
  }, [engines, effectiveTargetType]);

  // Group engines by family for display.
  const byFamily = useMemo(() => {
    const map = new Map<string, EngineDTO[]>();
    for (const e of compatibleEngines) {
      const arr = map.get(e.family_slug) ?? [];
      arr.push(e);
      map.set(e.family_slug, arr);
    }
    return Array.from(map.entries());
  }, [compatibleEngines]);

  const totalSelected = compatibleEngines.filter((e) => selectedEngines[e.slug]).length;

  const canSubmit =
    !submitting &&
    !!orgId &&
    totalSelected > 0 &&
    (targetMode === "pick"
      ? !!selectedTargetId
      : newTargetValue.trim().length > 0);

  async function submit() {
    if (!canSubmit || !orgId) return;
    setSubmitError(null);
    setSubmitting(true);
    try {
      // Resolve target_id — create if needed.
      let target_id = selectedTargetId;
      if (targetMode === "new") {
        const t = await api<TargetDTO>(`/orgs/${orgId}/targets`, {
          method: "POST",
          body: {
            type: newTargetType,
            value: newTargetValue.trim(),
            tags: [],
          },
        });
        target_id = t.id;
      }
      const payload: ScanCreateRequest = {
        target_id,
        profile: "standard",
        engine_slugs: compatibleEngines
          .filter((e) => selectedEngines[e.slug])
          .map((e) => e.slug),
      };
      const created = await api<ScanCreatedDTO>(`/orgs/${orgId}/scans`, {
        method: "POST",
        body: payload,
      });
      nav(`/scans/${created.scan_id}`);
    } catch (e) {
      setSubmitError(e instanceof ApiError ? e.message : "Échec du lancement du scan");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Lancer un scan OSINT</h1>
          <div className="page-subtitle">
            Toutes les sources sont passives — aucune connexion directe à la cible.
          </div>
        </div>
      </div>

      {loadError && (
        <div className="card" style={{ padding: 12, marginBottom: 14, color: "var(--danger)", fontSize: 13 }}>
          <Icon name="alert" size={13} /> {loadError}
        </div>
      )}

      <div style={{ display: "grid", gridTemplateColumns: "1fr 320px", gap: 18 }}>
        <div>
          <Card title="Cible">
            <div style={{ padding: 18 }}>
              <div style={{ display: "flex", gap: 8, marginBottom: 14 }}>
                <button
                  className={`btn sm ${targetMode === "pick" ? "primary" : ""}`}
                  onClick={() => setTargetMode("pick")}
                  disabled={!targets || targets.length === 0}
                >
                  Cible existante {targets && `(${targets.length})`}
                </button>
                <button
                  className={`btn sm ${targetMode === "new" ? "primary" : ""}`}
                  onClick={() => setTargetMode("new")}
                >
                  <Icon name="plus" size={11} /> Nouvelle cible
                </button>
              </div>

              {targetMode === "pick" ? (
                <div className="field">
                  <label>Sélectionne une cible déjà enregistrée</label>
                  <select
                    className="mono"
                    value={selectedTargetId}
                    onChange={(e) => setSelectedTargetId(e.target.value)}
                  >
                    {(targets ?? []).map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.value} ({t.type})
                      </option>
                    ))}
                  </select>
                </div>
              ) : (
                <>
                  <div className="field">
                    <label>Type de cible</label>
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                      {TARGET_TYPES.map((tt) => (
                        <button
                          key={tt.value}
                          className={`btn sm ${newTargetType === tt.value ? "primary" : ""}`}
                          onClick={() => setNewTargetType(tt.value)}
                        >
                          {tt.label}
                        </button>
                      ))}
                    </div>
                  </div>
                  <div className="field" style={{ marginTop: 12 }}>
                    <label>Valeur</label>
                    <input
                      value={newTargetValue}
                      onChange={(e) => setNewTargetValue(e.target.value)}
                      className="mono"
                      placeholder={
                        TARGET_TYPES.find((t) => t.value === newTargetType)?.placeholder ?? ""
                      }
                    />
                  </div>
                </>
              )}
            </div>
          </Card>

          <Card
            title="Moteurs compatibles"
            subtitle={
              effectiveTargetType
                ? `${totalSelected}/${compatibleEngines.length} sélectionnés · cible : ${effectiveTargetType}`
                : "Choisissez d'abord une cible"
            }
            actions={
              <>
                <button
                  className="btn ghost sm"
                  onClick={() => {
                    const all: Record<string, boolean> = {};
                    compatibleEngines.forEach((e) => { all[e.slug] = true; });
                    setSelectedEngines(all);
                  }}
                  disabled={compatibleEngines.length === 0}
                >
                  Tout cocher
                </button>
                <button
                  className="btn ghost sm"
                  onClick={() => setSelectedEngines({})}
                  disabled={compatibleEngines.length === 0}
                >
                  Tout décocher
                </button>
              </>
            }
            style={{ marginTop: 14 }}
          >
            <div style={{ padding: 4 }}>
              {engines === null ? (
                <div style={{ padding: 18, fontSize: 13, color: "var(--text-faint)" }}>
                  Chargement du catalogue…
                </div>
              ) : compatibleEngines.length === 0 ? (
                <div style={{ padding: 18, fontSize: 13, color: "var(--text-faint)" }}>
                  Aucun moteur disponible pour ce type de cible. D'autres moteurs sont planifiés —
                  consulte le <a className="mono" style={{ color: "var(--human)", cursor: "pointer" }} onClick={() => nav("/framework")}>Framework OSINT</a>.
                </div>
              ) : (
                byFamily.map(([famSlug, famEngines]) => (
                  <div key={famSlug} style={{ borderBottom: "1px solid var(--border-subtle)", padding: "12px 14px" }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 8 }}>
                      <Icon name="globe" size={14} className="muted" />
                      <div style={{ fontWeight: 500, fontSize: 13 }}>{famSlug}</div>
                      <span className="faint" style={{ fontSize: 11 }}>
                        {famEngines.filter((e) => selectedEngines[e.slug]).length}/{famEngines.length}
                      </span>
                    </div>
                    <div style={{ display: "grid", gridTemplateColumns: "1fr", gap: 6 }}>
                      {famEngines.map((e) => (
                        <label
                          key={e.slug}
                          style={{
                            display: "flex", alignItems: "flex-start", gap: 10, fontSize: 12.5,
                            padding: "8px 10px", borderRadius: 6, cursor: "pointer",
                            border: "1px solid var(--border-subtle)",
                          }}
                        >
                          <input
                            type="checkbox"
                            checked={!!selectedEngines[e.slug]}
                            onChange={(ev) => setSelectedEngines({ ...selectedEngines, [e.slug]: ev.target.checked })}
                            style={{ marginTop: 2 }}
                          />
                          <div style={{ flex: 1 }}>
                            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                              <span style={{ fontWeight: 500 }}>{e.name}</span>
                              <Pill variant={e.status === "stable" ? "success" : "warning"} dot>
                                {e.status}
                              </Pill>
                              {e.passive_only && <Pill>passif</Pill>}
                              <span className="faint mono" style={{ fontSize: 10 }}>v{e.version}</span>
                            </div>
                            <div className="faint" style={{ fontSize: 11.5, marginTop: 3 }}>
                              {e.description}
                            </div>
                            <div className="faint" style={{ fontSize: 10.5, marginTop: 4 }}>
                              {e.tools.length} outil{e.tools.length > 1 ? "s" : ""} :{" "}
                              {e.tools.map((t) => t.name).join(" · ")}
                            </div>
                          </div>
                        </label>
                      ))}
                    </div>
                  </div>
                ))
              )}
            </div>
          </Card>
        </div>

        <div>
          <Card title="Résumé">
            <div style={{ padding: 16 }}>
              <Estimate label="Cible" value={
                targetMode === "new"
                  ? (newTargetValue || "—")
                  : (targets?.find((t) => t.id === selectedTargetId)?.value ?? "—")
              } />
              <Estimate label="Type" value={effectiveTargetType ?? "—"} />
              <Estimate label="Moteurs sélectionnés" value={String(totalSelected)} />
              <Estimate
                label="Outils sollicités"
                value={String(
                  compatibleEngines
                    .filter((e) => selectedEngines[e.slug])
                    .reduce((acc, e) => acc + e.tools.length, 0),
                )}
              />
              {submitError && (
                <div style={{ marginTop: 12, padding: 10, background: "var(--danger-bg, rgba(255,0,0,0.06))", borderRadius: 6, color: "var(--danger)", fontSize: 12.5 }}>
                  {submitError}
                </div>
              )}
              <button
                className="btn primary lg"
                style={{ width: "100%", justifyContent: "center", marginTop: 12, opacity: canSubmit ? 1 : 0.5 }}
                onClick={submit}
                disabled={!canSubmit}
              >
                <Icon name="play" size={13} />{" "}
                {submitting ? "Lancement…" : "Lancer le scan"}
              </button>
              <div
                className="faint"
                style={{ fontSize: 10.5, marginTop: 8, textAlign: "center", display: "flex", alignItems: "center", justifyContent: "center", gap: 4 }}
              >
                <Icon name="lock" size={10} /> Sources passives uniquement
              </div>
            </div>
          </Card>

          <Card
            className="ai-glow"
            title={
              <span style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <span className="ai-avatar" style={{ width: 18, height: 18, fontSize: 8 }}>AI</span> Catalogue
              </span>
            }
            style={{ marginTop: 14 }}
          >
            <div style={{ padding: 16, fontSize: 12.5, lineHeight: 1.55 }}>
              Sprint 1 livre <b>{engines?.length ?? 0}</b> moteur{(engines?.length ?? 0) > 1 ? "s" : ""}.
              D'autres familles (SOCMINT, IMINT/GEOINT, SIGINT, CTI) sont planifiées — visibles
              dans le{" "}
              <a className="mono" style={{ color: "var(--ai)", cursor: "pointer" }} onClick={() => nav("/framework")}>
                Framework OSINT
              </a>.
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}

function Estimate({ label, value }: { label: string; value: string }) {
  return (
    <div style={{ display: "flex", justifyContent: "space-between", padding: "6px 0", fontSize: 13, borderBottom: "1px solid var(--border-subtle)" }}>
      <span className="muted">{label}</span>
      <span style={{ fontWeight: 500 }} className="mono">{value}</span>
    </div>
  );
}
