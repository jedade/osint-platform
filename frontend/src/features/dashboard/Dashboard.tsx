import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { Card, Pill } from "@/components/UI";
import { ScoreGauge, ScoreTrend, scoreColor } from "@/components/ScoreGauge";
import { api, ApiError } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { fetchEngines } from "@/lib/catalog";
import { activeOrgId } from "@/types/api";
import {
  completeStep,
  fetchOnboarding,
  markTourShownThisSession,
  wasTourShownThisSession,
} from "@/lib/onboarding";
import { OnboardingTour, type TourExit } from "@/features/onboarding/OnboardingTour";
import type {
  EngineDTO,
  ScanDTO,
  ScanScoreDTO,
  ScoreHistoryPointDTO,
  TargetDTO,
} from "@/types/api";

// Honest dashboard: every number comes from the backend.
// Fake "371 findings / 12 alerts" placeholders removed — they pretended the
// platform had data it doesn't yet, and clashed with the engine reality.

export function Dashboard() {
  const nav = useNavigate();
  const orgId = useAuthStore((s) => activeOrgId(s.me));
  const me = useAuthStore((s) => s.me);
  const [showTour, setShowTour] = useState(false);

  const [targets, setTargets] = useState<TargetDTO[] | null>(null);
  const [scans, setScans] = useState<ScanDTO[] | null>(null);
  const [engines, setEngines] = useState<EngineDTO[] | null>(null);
  const [scores, setScores] = useState<ScanScoreDTO[] | null>(null);
  const [trendsByTarget, setTrendsByTarget] = useState<Record<string, number[]>>({});
  const [loadError, setLoadError] = useState<string | null>(null);

  // --- onboarding tour (unchanged behaviour) -------------------------------
  useEffect(() => {
    if (!orgId) return;
    if (wasTourShownThisSession()) return;
    let cancelled = false;
    fetchOnboarding(orgId)
      .then((state) => {
        if (cancelled) return;
        if (!state.tour_completed) {
          setShowTour(true);
          markTourShownThisSession();
        }
      })
      .catch(() => { /* silent */ });
    return () => { cancelled = true; };
  }, [orgId]);

  useEffect(() => {
    function onReplay() { setShowTour(true); }
    window.addEventListener("osintia:replay-tour", onReplay);
    return () => window.removeEventListener("osintia:replay-tour", onReplay);
  }, []);

  async function handleTourDone(exit: TourExit) {
    setShowTour(false);
    if (exit === "never_again" || exit === "completed") {
      if (!orgId) return;
      try {
        await completeStep(orgId, "tour");
      } catch { /* non-fatal */ }
    }
  }

  // --- live data -----------------------------------------------------------
  useEffect(() => {
    if (!orgId) return;
    let cancelled = false;
    (async () => {
      try {
        const [tgts, scs, engs, latestScores] = await Promise.all([
          api<TargetDTO[]>(`/orgs/${orgId}/targets`),
          api<ScanDTO[]>(`/orgs/${orgId}/scans`),
          fetchEngines(),
          api<ScanScoreDTO[]>(`/orgs/${orgId}/scores/latest`).catch(() => [] as ScanScoreDTO[]),
        ]);
        if (cancelled) return;
        setTargets(tgts);
        setScans(scs);
        setEngines(engs);
        setScores(latestScores);
        // Fetch trend per scored target (oldest→newest for the sparkline)
        const trendEntries = await Promise.all(
          latestScores.map(async (s) => {
            try {
              const points = await api<ScoreHistoryPointDTO[]>(
                `/orgs/${orgId}/targets/${s.target_id}/scores`,
              );
              // API returns most-recent first → reverse for chronological line
              return [s.target_id, points.slice().reverse().map((p) => p.total)] as const;
            } catch {
              return [s.target_id, [s.total]] as const;
            }
          }),
        );
        if (!cancelled) {
          setTrendsByTarget(Object.fromEntries(trendEntries));
        }
      } catch (e) {
        if (!cancelled) {
          setLoadError(e instanceof ApiError ? e.message : "Erreur de chargement");
        }
      }
    })();
    return () => { cancelled = true; };
  }, [orgId]);

  // --- derived ------------------------------------------------------------
  const activeScans = useMemo(
    () =>
      (scans ?? []).filter(
        (s) =>
          s.status === "running" ||
          s.status === "queued" ||
          s.status === "aggregating" ||
          s.status === "verifying",
      ),
    [scans],
  );
  const recentScans = useMemo(
    () => (scans ?? []).slice(0, 8),
    [scans],
  );
  const completedScans7d = useMemo(() => {
    if (!scans) return 0;
    const cutoff = Date.now() - 7 * 24 * 3600 * 1000;
    return scans.filter((s) =>
      s.status === "completed" && new Date(s.requested_at).getTime() >= cutoff,
    ).length;
  }, [scans]);

  // Average score across the org's targets (simple arithmetic mean).
  const avgScore = useMemo(() => {
    if (!scores || scores.length === 0) return null;
    return Math.round(scores.reduce((a, s) => a + s.total, 0) / scores.length);
  }, [scores]);

  const firstName = me?.user?.full_name?.split(" ")[0] ?? "vous";

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Bonjour {firstName}</h1>
          <div className="page-subtitle">
            {targets === null
              ? "Chargement…"
              : `${targets.length} cible${targets.length > 1 ? "s" : ""} · ${activeScans.length} scan${activeScans.length > 1 ? "s" : ""} en cours · ${completedScans7d} scan${completedScans7d > 1 ? "s" : ""} terminés (7j)`}
          </div>
        </div>
        <div className="page-header-actions">
          <button className="btn primary" onClick={() => nav("/scans/new")}>
            <Icon name="plus" size={13} /> Nouveau scan
          </button>
        </div>
      </div>

      {loadError && (
        <div className="card" style={{ padding: 12, marginBottom: 14, color: "var(--warning)", fontSize: 13 }}>
          <Icon name="alert" size={13} /> {loadError}
        </div>
      )}

      <div className="stat-grid">
        <Stat label="Cibles" value={fmtCount(targets?.length)} />
        <Stat label="Scans (7j)" value={fmtCount(completedScans7d)} />
        <Stat label="Scans en cours" value={fmtCount(activeScans.length)} color={activeScans.length > 0 ? "var(--human)" : undefined} />
        <Stat label="Moteurs disponibles" value={fmtCount(engines?.length)} />
      </div>

      {scores && scores.length > 0 && (
        <Card
          title="Score sécurité par cible"
          subtitle={
            avgScore !== null
              ? `Moyenne organisation : ${avgScore}/100 sur ${scores.length} cible${scores.length > 1 ? "s" : ""} scanné${scores.length > 1 ? "es" : "e"}`
              : undefined
          }
          style={{ marginTop: 14 }}
        >
          <div style={{ display: "flex", padding: 18, gap: 28, alignItems: "center", flexWrap: "wrap" }}>
            {avgScore !== null && (
              <ScoreGauge
                total={avgScore}
                grade={gradeFor(avgScore)}
                size={110}
                label="Moyenne"
              />
            )}
            <div style={{ flex: 1, minWidth: 320 }}>
              <table className="tbl">
                <thead>
                  <tr>
                    <th>Cible</th>
                    <th style={{ width: 50 }}>Score</th>
                    <th style={{ width: 50 }}>Note</th>
                    <th style={{ width: 120 }}>Évolution</th>
                    <th>Dernier scan</th>
                  </tr>
                </thead>
                <tbody>
                  {scores.map((s) => {
                    const tgt = targets?.find((t) => t.id === s.target_id);
                    const trend = trendsByTarget[s.target_id] ?? [s.total];
                    return (
                      <tr
                        key={s.id}
                        onClick={() => nav(`/scans/${s.scan_id}/report`)}
                        style={{ cursor: "pointer" }}
                      >
                        <td>
                          <span className="mono" style={{ fontSize: 12.5 }}>
                            {tgt?.value ?? s.target_id.slice(0, 8)}
                          </span>
                          {tgt && (
                            <span className="faint" style={{ fontSize: 10.5, marginLeft: 6 }}>
                              {tgt.type}
                            </span>
                          )}
                        </td>
                        <td className="tabular" style={{ fontWeight: 600, color: scoreColor(s.total) }}>
                          {s.total}
                        </td>
                        <td>
                          <span
                            style={{
                              fontSize: 11,
                              fontWeight: 600,
                              color: scoreColor(s.total),
                              padding: "1px 6px",
                              border: `1px solid ${scoreColor(s.total)}`,
                              borderRadius: 4,
                            }}
                          >
                            {s.grade}
                          </span>
                        </td>
                        <td><ScoreTrend values={trend} width={100} height={24} /></td>
                        <td className="faint" style={{ fontSize: 11.5 }}>
                          {relativeTime(s.computed_at)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </Card>
      )}

      <div style={{ display: "grid", gridTemplateColumns: "1.6fr 1fr", gap: 14 }}>
        <Card
          title="Scans récents"
          subtitle={recentScans.length > 0 ? "Cliquez pour voir le détail" : undefined}
          actions={
            <button className="btn primary sm" onClick={() => nav("/scans/new")}>
              <Icon name="plus" size={12} /> Lancer
            </button>
          }
        >
          {scans === null ? (
            <div style={{ padding: 18, fontSize: 13, color: "var(--text-faint)" }}>Chargement…</div>
          ) : recentScans.length === 0 ? (
            <EmptyState
              icon="scan"
              title="Aucun scan encore"
              hint="Lance ton premier scan OSINT en quelques clics."
              cta={{ label: "Lancer un scan", onClick: () => nav("/scans/new") }}
            />
          ) : (
            <table className="tbl">
              <thead>
                <tr>
                  <th>Cible</th>
                  <th>Statut</th>
                  <th>Moteurs</th>
                  <th>Demandé</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {recentScans.map((s) => (
                  <tr key={s.id} onClick={() => nav(`/scans/${s.id}`)} style={{ cursor: "pointer" }}>
                    <td>
                      <span className="mono">
                        {targets?.find((t) => t.id === s.target_id)?.value ?? s.target_id.slice(0, 8)}
                      </span>
                    </td>
                    <td>
                      <Pill variant={statusVariant(s.status)} dot>{statusLabel(s.status)}</Pill>
                    </td>
                    <td className="tabular muted" style={{ fontSize: 12 }}>
                      {s.requested_engine_slugs.length}
                    </td>
                    <td className="faint" style={{ fontSize: 12 }}>
                      {relativeTime(s.requested_at)}
                    </td>
                    <td style={{ textAlign: "right" }}>
                      <Icon name="chev-right" size={14} className="faint" />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>

        <Card
          title="Cibles surveillées"
          actions={
            <button className="btn ghost sm" onClick={() => nav("/inventory")}>
              Voir tout <Icon name="chev-right" size={12} />
            </button>
          }
        >
          {targets === null ? (
            <div style={{ padding: 18, fontSize: 13, color: "var(--text-faint)" }}>Chargement…</div>
          ) : targets.length === 0 ? (
            <EmptyState
              icon="target"
              title="Aucune cible"
              hint="Ajoute ta première cible (domaine, IP, email…) lors du prochain scan."
            />
          ) : (
            <div style={{ padding: "4px 0" }}>
              {targets.slice(0, 8).map((t) => (
                <div
                  key={t.id}
                  style={{
                    display: "flex", alignItems: "center", gap: 10,
                    padding: "10px 16px", borderBottom: "1px solid var(--border-subtle)",
                  }}
                >
                  <Pill>{t.type}</Pill>
                  <span className="mono" style={{ fontSize: 12.5, flex: 1, wordBreak: "break-all" }}>
                    {t.value}
                  </span>
                  <span className="faint" style={{ fontSize: 11 }}>
                    {relativeTime(t.created_at)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>

      <div style={{ marginTop: 14 }}>
        <Card
          title="Catalogue de moteurs"
          subtitle={engines ? `${engines.length} moteur${engines.length > 1 ? "s" : ""} actif${engines.length > 1 ? "s" : ""} · 100 % passif` : ""}
          actions={
            <button className="btn ghost sm" onClick={() => nav("/framework")}>
              Voir le framework <Icon name="chev-right" size={12} />
            </button>
          }
        >
          <div style={{ padding: 14 }}>
            {engines === null ? (
              <div style={{ fontSize: 13, color: "var(--text-faint)" }}>Chargement…</div>
            ) : engines.length === 0 ? (
              <div style={{ fontSize: 13, color: "var(--text-faint)" }}>
                Aucun moteur n'est encore actif. Lance la commande{" "}
                <code className="mono">make migrate</code> pour seeder le catalogue.
              </div>
            ) : (
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 10 }}>
                {engines.map((e) => (
                  <div
                    key={e.slug}
                    className="engine-card done"
                    style={{ cursor: "default" }}
                  >
                    <div className="engine-head">
                      <Icon name="check" size={10} style={{ color: "var(--success)" }} />
                      <span className="name">{e.name}</span>
                      <span className="count faint" style={{ fontSize: 10 }}>{e.tools.length} outils</span>
                    </div>
                    <div className="engine-tools">
                      {e.tools.map((t) => t.name).join(" · ")}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </Card>
      </div>

      {showTour && <OnboardingTour onDone={handleTourDone} />}
    </div>
  );
}

// ---- Sub-components --------------------------------------------------------

function Stat({ label, value, color }: { label: string; value: string; color?: string }) {
  return (
    <div className="stat">
      <div className="stat-label">{label}</div>
      <div className="stat-value" style={color ? { color } : undefined}>{value}</div>
    </div>
  );
}

function EmptyState({
  icon, title, hint, cta,
}: {
  icon: "scan" | "target";
  title: string;
  hint: string;
  cta?: { label: string; onClick: () => void };
}) {
  return (
    <div style={{ padding: 28, textAlign: "center" }}>
      <Icon name={icon} size={24} className="faint" />
      <div style={{ fontSize: 14, fontWeight: 500, marginTop: 10 }}>{title}</div>
      <div className="faint" style={{ fontSize: 12, marginTop: 4 }}>{hint}</div>
      {cta && (
        <button className="btn primary sm" style={{ marginTop: 14 }} onClick={cta.onClick}>
          {cta.label}
        </button>
      )}
    </div>
  );
}

// ---- Helpers ---------------------------------------------------------------

function fmtCount(n: number | null | undefined): string {
  if (n === null || n === undefined) return "—";
  return String(n);
}

// Mirrors services/osint-orchestrator/.../scoring.py:_grade
function gradeFor(total: number): "A+" | "A" | "B" | "C" | "D" | "F" {
  if (total >= 95) return "A+";
  if (total >= 85) return "A";
  if (total >= 75) return "B";
  if (total >= 60) return "C";
  if (total >= 40) return "D";
  return "F";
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
