import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Icon } from "@/components/Icon";
import { Card, Pill } from "@/components/UI";
import { ScoreGauge } from "@/components/ScoreGauge";
import { api, ApiError } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { ScanTabs } from "@/features/scan/ScanTabs";
import { activeOrgId } from "@/types/api";
import type {
  CitationDTO,
  ReportDTO,
  ReportStatusDTO,
  ScanDetailDTO,
  ScanScoreDTO,
  TargetDTO,
} from "@/types/api";

// Renders the AI narrative for a completed scan.
//
// Polling strategy: if the scan is `completed` but no report exists yet,
// the aggregator is still running (a few seconds typically). We poll
// /report/status every 3s until ready, then GET /report once.

const STATUS_POLL_MS = 3000;
// Give up after ~24s. Past that we assume the auto-gen silently failed
// (LLM rejected, network, etc.) and switch to the manual-retry state —
// the regenerate POST surfaces the real error if there is one.
const MAX_STATUS_POLLS = 8;

export function ScanReport() {
  const { id: scanId } = useParams<{ id: string }>();
  const nav = useNavigate();
  const orgId = useAuthStore((s) => activeOrgId(s.me));

  const [scan, setScan] = useState<ScanDetailDTO | null>(null);
  const [target, setTarget] = useState<TargetDTO | null>(null);
  const [report, setReport] = useState<ReportDTO | null>(null);
  const [score, setScore] = useState<ScanScoreDTO | null>(null);
  const [statusReason, setStatusReason] = useState<string | null>(null);
  const [pollExhausted, setPollExhausted] = useState(false);
  const [autoTriggered, setAutoTriggered] = useState(false);
  const [regenerating, setRegenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // 1) Header data (scan + target + score) — one shot. Score may 404 if the
  // scan has no successful runs; that's expected, we just don't render it.
  useEffect(() => {
    if (!orgId || !scanId) return;
    let cancelled = false;
    (async () => {
      try {
        const d = await api<ScanDetailDTO>(`/orgs/${orgId}/scans/${scanId}`);
        if (cancelled) return;
        setScan(d);
        try {
          const t = await api<TargetDTO>(`/orgs/${orgId}/targets/${d.scan.target_id}`);
          if (!cancelled) setTarget(t);
        } catch { /* non-fatal */ }
        try {
          const s = await api<ScanScoreDTO>(`/orgs/${orgId}/scans/${scanId}/score`);
          if (!cancelled) setScore(s);
        } catch (e) {
          // 404 = no score yet (no successful run); silent.
          if (e instanceof ApiError && e.status !== 404) {
            // any other failure: log but don't block the page
            // eslint-disable-next-line no-console
            console.warn("score fetch failed", e);
          }
        }
      } catch (e) {
        if (!cancelled) setError(e instanceof ApiError ? e.message : "Erreur de chargement");
      }
    })();
    return () => { cancelled = true; };
  }, [orgId, scanId]);

  // 2) Report fetch w/ polling fallback when scan is completed but report missing
  useEffect(() => {
    if (!orgId || !scanId) return;
    let cancelled = false;
    let attempts = 0;

    async function loadReport(): Promise<void> {
      try {
        const r = await api<ReportDTO>(`/orgs/${orgId}/scans/${scanId}/report`);
        if (!cancelled) {
          setReport(r);
          setStatusReason(null);
        }
      } catch (e) {
        if (cancelled) return;
        if (e instanceof ApiError && e.status === 404) {
          // Not ready — check status to decide whether to poll or give up.
          await checkStatus();
        } else {
          setError(e instanceof ApiError ? e.message : "Erreur de chargement du rapport");
        }
      }
    }

    async function checkStatus(): Promise<void> {
      try {
        const s = await api<ReportStatusDTO>(`/orgs/${orgId}/scans/${scanId}/report/status`);
        if (cancelled) return;
        setStatusReason(s.reason);
        if (s.ready) {
          loadReport();
          return;
        }
        attempts += 1;
        if (attempts < MAX_STATUS_POLLS && (s.reason === "generating" || s.reason === "scan_not_complete")) {
          setTimeout(() => { if (!cancelled) checkStatus(); }, STATUS_POLL_MS);
        } else {
          // Out of attempts → expose the manual retry path. Common cause:
          // LLM provider rejected the prompt (auth error, validation failure)
          // and the auto path swallowed it. Manual POST will surface the
          // real error to the user.
          setPollExhausted(true);
        }
      } catch (e) {
        if (!cancelled) setError(e instanceof ApiError ? e.message : "Erreur réseau");
      }
    }

    loadReport();
    return () => { cancelled = true; };
  }, [orgId, scanId]);

  // `force=true` = explicit user intent ("Régénérer") → re-bills the LLM.
  // `force=false` = idempotent: backend returns the existing report if one
  // already exists (no LLM call, no cost). Used by the auto-trigger.
  async function regenerate(force: boolean = true) {
    if (!orgId || !scanId || regenerating) return;
    setRegenerating(true);
    setError(null);
    try {
      const url = `/orgs/${orgId}/scans/${scanId}/report${force ? "?force=true" : ""}`;
      const r = await api<ReportDTO>(url, { method: "POST" });
      setReport(r);
      setPollExhausted(false);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Échec de régénération");
    } finally {
      setRegenerating(false);
    }
  }

  // Auto-trigger: when polling exhausts on a completed scan and no report
  // has materialised, fire the generation ONCE without making the user
  // click. force=false so we don't accidentally re-bill an existing report
  // (would only happen during a race where the report just landed).
  useEffect(() => {
    if (!pollExhausted || autoTriggered || report || regenerating) return;
    if (scan?.scan.status !== "completed") return;
    setAutoTriggered(true);
    regenerate(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pollExhausted, autoTriggered, report, regenerating, scan?.scan.status]);

  if (!scanId) {
    return <div className="card" style={{ padding: 18 }}>Scan invalide.</div>;
  }

  const targetLabel = target?.value ?? scan?.scan.target_id.slice(0, 8) ?? "…";

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="faint" style={{ fontSize: 12, marginBottom: 4 }}>
            <a style={{ cursor: "pointer", color: "var(--human)" }} onClick={() => nav(`/scans/${scanId}`)}>
              ← retour à l'aperçu
            </a>
            {" · "}
            <span className="mono">{targetLabel}</span>
          </div>
          <h1 className="page-title">Rapport IA</h1>
          <div className="page-subtitle">
            Narration générée à partir des données du scan, avec citations vérifiables.
          </div>
        </div>
        <div className="page-header-actions">
          {report && (
            <button
              className="btn"
              onClick={() => {
                // Explicit confirm because regenerating re-bills the LLM
                // (a fresh provider call counts against the free-tier quota).
                if (window.confirm(
                  "Régénérer le rapport ?\n\n"
                  + "Le rapport actuel sera remplacé et un nouvel appel LLM "
                  + "sera facturé sur ta quota free-tier."
                )) {
                  regenerate(true);
                }
              }}
              disabled={regenerating}
              title="Re-générer le rapport (consomme une requête LLM)"
            >
              <Icon name="sparkles" size={13} />{" "}
              {regenerating ? "Génération…" : "Régénérer"}
            </button>
          )}
        </div>
      </div>

      <ScanTabs scanId={scanId} />

      {error && (
        <div className="card" style={{ padding: 12, marginBottom: 14, color: "var(--danger)", fontSize: 13 }}>
          <Icon name="alert" size={13} /> {error}
        </div>
      )}

      {score && <ScoreCard score={score} />}

      {report ? (
        <ReportView report={report} />
      ) : (
        <Card title="Rapport non disponible">
          <div style={{ padding: 28, textAlign: "center" }}>
            <Icon
              name={pollExhausted ? "alert" : "sparkles"}
              size={24}
              className="faint"
              style={pollExhausted ? { color: "var(--warning)" } : undefined}
            />
            <div style={{ fontSize: 14, fontWeight: 500, marginTop: 10 }}>
              {regenerating
                ? "Génération en cours — quelques secondes…"
                : pollExhausted
                  ? "La génération automatique n'a pas abouti"
                  : statusReason === "scan_not_complete"
                    ? "Le scan n'est pas encore terminé."
                    : statusReason === "generating"
                      ? "L'IA rédige le rapport — quelques secondes…"
                      : statusReason === "llm_failed"
                        ? "Le service IA n'a pas répondu."
                        : "Chargement…"}
            </div>
            <div className="faint" style={{ fontSize: 12, marginTop: 6, maxWidth: 480, marginLeft: "auto", marginRight: "auto" }}>
              {pollExhausted ? (
                <>
                  Causes courantes : clé API LLM invalide, quota dépassé, ou
                  réponse du modèle non conforme au schéma attendu.
                  Cliquez pour réessayer — l'erreur exacte s'affichera.
                </>
              ) : (
                "La page se rafraîchit automatiquement."
              )}
            </div>
            {scan?.scan.status === "completed" && (pollExhausted || statusReason === "llm_failed") && (
              <button
                className="btn primary sm"
                style={{ marginTop: 14 }}
                // Empty-state retry: force=false (idempotent). If a report
                // landed between polls we just pick it up; otherwise the
                // service generates one fresh.
                onClick={() => regenerate(false)}
                disabled={regenerating}
              >
                <Icon name="sparkles" size={12} />{" "}
                {regenerating ? "Génération en cours…" : "Générer le rapport"}
              </button>
            )}
            {pollExhausted && (
              <div className="faint mono" style={{ fontSize: 10.5, marginTop: 14 }}>
                Astuce : <code>docker compose logs osint-orchestrator | grep -E "report_|llm_"</code>
              </div>
            )}
          </div>
        </Card>
      )}
    </div>
  );
}

// ---- Score card — gauge + per-category breakdown + collapsible penalties --

function ScoreCard({ score }: { score: ScanScoreDTO }) {
  const categories = Object.entries(score.breakdown_json);
  const lang: "fr" | "en" = "fr"; // could read from AppContext later
  return (
    <Card style={{ marginBottom: 14 }}>
      <div style={{ padding: 18, display: "flex", gap: 24, alignItems: "center", flexWrap: "wrap" }}>
        <ScoreGauge total={score.total} grade={score.grade} size={120} label="Score sécurité" />
        <div style={{ flex: 1, minWidth: 280 }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 8 }}>
            <span className="faint" style={{ fontSize: 11, textTransform: "uppercase", letterSpacing: "0.05em" }}>
              Par catégorie · barème {score.rubric_version}
            </span>
            <ScoreInterpretation total={score.total} grade={score.grade} />
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))", gap: 10 }}>
            {categories.map(([cat, b]) => (
              <CategoryBar key={cat} category={cat} score={b.score} penaltyCount={b.penalty_count} />
            ))}
          </div>
        </div>
      </div>

      {/* How the score is computed — collapsible, always present. The user
          asked for transparency on "ce que veut dire ce score". */}
      <ScoreExplainer />

      {score.penalties_json.length > 0 && (
        <details style={{ borderTop: "1px solid var(--border-subtle)" }}>
          <summary style={{ padding: "12px 18px", cursor: "pointer", fontSize: 13, fontWeight: 500 }}>
            Détail des pénalités ({score.penalties_json.length})
          </summary>
          <div style={{ padding: "0 18px 14px" }}>
            <table className="tbl" style={{ marginTop: 4 }}>
              <thead>
                <tr>
                  <th>Sévérité</th>
                  <th>Catégorie</th>
                  <th>Signal</th>
                  <th>Explication</th>
                  <th style={{ textAlign: "right" }}>−pts</th>
                </tr>
              </thead>
              <tbody>
                {score.penalties_json.map((p, i) => (
                  <tr key={`${p.signal_id}-${i}`}>
                    <td><Pill variant={severityVariant(p.severity)} dot>{p.severity}</Pill></td>
                    <td className="muted" style={{ fontSize: 12 }}>{p.category}</td>
                    <td className="mono" style={{ fontSize: 11.5 }}>{p.signal_id}</td>
                    <td style={{ fontSize: 12 }}>{lang === "fr" ? p.note_fr : p.note_en}</td>
                    <td className="tabular" style={{ textAlign: "right", color: "var(--danger)", fontWeight: 600 }}>
                      −{p.penalty}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </Card>
  );
}

function ScoreInterpretation({ total, grade }: { total: number; grade: string }) {
  // One-liner that translates the number into business meaning.
  const tone =
    total >= 85 ? { c: "var(--success)", label: "Posture saine" }
      : total >= 60 ? { c: "var(--info, var(--human))", label: "À améliorer" }
        : total >= 40 ? { c: "var(--warning)", label: "À durcir" }
          : { c: "var(--danger)", label: "Action urgente" };
  return (
    <span
      style={{
        fontSize: 11.5, fontWeight: 600, color: tone.c,
        padding: "3px 9px", border: `1px solid ${tone.c}`, borderRadius: 999,
        whiteSpace: "nowrap",
      }}
      title={`${tone.label} (grade ${grade})`}
    >
      {tone.label}
    </span>
  );
}

function ScoreExplainer() {
  // Transparency on how the score is computed. Same content as the rubric
  // in domain/scoring.py — must stay in sync if v1 is ever bumped.
  return (
    <details style={{ borderTop: "1px solid var(--border-subtle)" }}>
      <summary style={{ padding: "12px 18px", cursor: "pointer", fontSize: 13, fontWeight: 500 }}>
        Comment ce score est calculé
      </summary>
      <div style={{ padding: "0 18px 16px", fontSize: 12.5, lineHeight: 1.6, color: "var(--text)" }}>
        <p style={{ marginTop: 0 }}>
          Le score est <b>déterministe</b> et <b>auditable</b> — pas de magie
          IA, pas de pondération opaque. Chaque scan part de <b>100/100</b>,
          puis on retire des points pour chaque signal de sécurité déclenché.
        </p>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 10, margin: "12px 0" }}>
          <RubricCell color="var(--danger)" label="Critique" pts="−25" why="Politique permissive, contournement direct possible" />
          <RubricCell color="var(--warning)" label="Élevé" pts="−15" why="Vulnérabilité importante (DMARC=none, NS unique...)" />
          <RubricCell color="var(--info, var(--human))" label="Moyen" pts="−8" why="À corriger sous 30 j (CAA manquant, etc.)" />
          <RubricCell color="var(--success)" label="OK / info" pts="±0" why="Bonne pratique respectée — pour info" />
        </div>
        <p style={{ marginBottom: 8 }}><b>Lecture du grade</b></p>
        <ul style={{ margin: "0 0 12px 0", paddingLeft: 18 }}>
          <li><b>A+</b> ≥ 95, <b>A</b> ≥ 85 — posture saine, surveiller pour ne pas régresser</li>
          <li><b>B</b> ≥ 75, <b>C</b> ≥ 60 — points d'amélioration concrets, prioriser le top 3</li>
          <li><b>D</b> ≥ 40, <b>F</b> &lt; 40 — action urgente, plusieurs signaux à corriger</li>
        </ul>
        <p style={{ marginBottom: 0 }}>
          La <b>note par catégorie</b> applique le même barème, mais ne tient
          compte que des signaux de cette catégorie. Une note basse dans
          <em> mail</em> ne fait pas baisser le score <em>tls</em>.
        </p>
        <p className="faint" style={{ fontSize: 11, marginTop: 12, marginBottom: 0 }}>
          Barème versionné — chaque scan stocke <code className="mono">rubric_version</code>
          pour rester comparable dans le temps même si on change les règles.
        </p>
      </div>
    </details>
  );
}

function RubricCell({ color, label, pts, why }: { color: string; label: string; pts: string; why: string }) {
  return (
    <div style={{ border: `1px solid ${color}`, borderRadius: 6, padding: 10 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 4 }}>
        <span style={{ fontSize: 12, fontWeight: 600, color }}>{label}</span>
        <span className="tabular" style={{ fontSize: 12, fontWeight: 700, color }}>{pts}</span>
      </div>
      <div className="faint" style={{ fontSize: 11, lineHeight: 1.4 }}>{why}</div>
    </div>
  );
}

function CategoryBar({ category, score, penaltyCount }: { category: string; score: number; penaltyCount: number }) {
  const color = score >= 85 ? "var(--success)" : score >= 60 ? "var(--info, var(--human))" : score >= 40 ? "var(--warning)" : "var(--danger)";
  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
        <span style={{ fontSize: 12, fontWeight: 500, textTransform: "capitalize" }}>{categoryLabel(category)}</span>
        <span className="tabular" style={{ fontSize: 12, color }}>{score}</span>
      </div>
      <div className="progress" style={{ height: 4 }}>
        <div className="bar" style={{ width: `${score}%`, background: color }} />
      </div>
      <div className="faint" style={{ fontSize: 10.5, marginTop: 3 }}>
        {penaltyCount === 0 ? "aucun problème" : `${penaltyCount} signal${penaltyCount > 1 ? "s" : ""}`}
      </div>
    </div>
  );
}

function categoryLabel(cat: string): string {
  switch (cat) {
    case "mail": return "Mail (SPF/DMARC/DKIM)";
    case "dns": return "DNS (résilience)";
    case "tls": return "TLS / Certificats";
    case "other": return "Autres";
    default: return cat;
  }
}

function severityVariant(sev: string): "warning" | "default" {
  switch (sev) {
    case "critical":
    case "high":
    case "medium":
      return "warning";
    default:
      return "default";
  }
}

// ---- Markdown + citations renderer ---------------------------------------

type ReportMode = "manager" | "technical";

function ReportView({ report }: { report: ReportDTO }) {
  const citationsByMarker = new Map<string, CitationDTO>();
  for (const c of report.citations_json) citationsByMarker.set(c.marker, c);
  const [view, setView] = useState<ReportMode>("manager");
  // Default to manager — it's the entry-point for non-technical readers.
  // The technical view is one click away.

  return (
    <div>
      {/* View toggle — pill-style, top of the report area */}
      <div
        style={{
          display: "flex", gap: 4, marginBottom: 12, padding: 4,
          border: "1px solid var(--border-subtle)", borderRadius: 999,
          width: "fit-content", background: "var(--surface)",
        }}
      >
        <ViewTab
          active={view === "manager"}
          onClick={() => setView("manager")}
          icon="report"
          label="Vue manager"
          sub="Synthèse business"
        />
        <ViewTab
          active={view === "technical"}
          onClick={() => setView("technical")}
          icon="cmd"
          label="Vue technique"
          sub="Par moteur, sourcé"
        />
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 280px", gap: 14 }}>
        <Card>
          {view === "manager" ? (
            <ManagerBody report={report} citations={citationsByMarker} />
          ) : (
            <TechnicalBody report={report} citations={citationsByMarker} />
          )}
        </Card>

      <div>
        <Card
          title="Sources citées"
          subtitle={citationsSubtitle(report.citations_json)}
        >
          <div style={{ padding: 14 }}>
            {report.citations_json.length === 0 && (
              <div className="faint" style={{ fontSize: 12 }}>Aucune citation dans le rapport.</div>
            )}
            {report.citations_json.map((c) => (
              <CitationRow key={c.marker} cite={c} />
            ))}
          </div>
        </Card>

        {report.provider && (
          <Card title="Provenance" style={{ marginTop: 14 }}>
            <div style={{ padding: 14, fontSize: 12 }}>
              <Row label="Provider" value={report.provider} />
              <Row label="Modèle" value={report.model ?? "—"} />
              <Row label="Prompt" value={report.prompt_version ?? "—"} />
              <Row label="Généré" value={new Date(report.generated_at).toLocaleString()} />
              {report.regenerated_at && (
                <Row label="Régénéré" value={new Date(report.regenerated_at).toLocaleString()} />
              )}
            </div>
          </Card>
        )}
      </div>
      </div>
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div style={{ display: "flex", justifyContent: "space-between", padding: "5px 0", fontSize: 12 }}>
      <span className="muted">{label}</span>
      <span className="mono">{value}</span>
    </div>
  );
}

// ---- Manager / Technical view bodies + tab control -----------------------

function ViewTab({
  active, onClick, icon, label, sub,
}: {
  active: boolean;
  onClick: () => void;
  icon: "report" | "cmd";
  label: string;
  sub: string;
}) {
  return (
    <button
      onClick={onClick}
      style={{
        display: "flex", alignItems: "center", gap: 8,
        padding: "8px 14px", borderRadius: 999,
        border: "none", background: active ? "var(--ai-bg)" : "transparent",
        color: active ? "var(--ai)" : "var(--text-faint)",
        cursor: "pointer", transition: "all 0.15s",
        fontFamily: "inherit",
      }}
    >
      <Icon name={icon} size={13} />
      <div style={{ textAlign: "left", lineHeight: 1.1 }}>
        <div style={{ fontSize: 12.5, fontWeight: active ? 600 : 500 }}>{label}</div>
        <div style={{ fontSize: 9.5, opacity: 0.75 }}>{sub}</div>
      </div>
    </button>
  );
}

function ManagerBody({
  report, citations,
}: { report: ReportDTO; citations: Map<string, CitationDTO> }) {
  // Manager view: bigger typography, exec_summary as the hero, no per-engine
  // citations in the foreground (the manager doesn't care about [^src_3]).
  return (
    <div style={{ padding: "28px 32px", maxWidth: 720 }}>
      <div
        style={{
          fontSize: 10.5, textTransform: "uppercase", letterSpacing: "0.08em",
          color: "var(--ai)", marginBottom: 12, fontWeight: 600,
        }}
      >
        Synthèse manager
      </div>
      <div
        className="markdown-body"
        style={{
          fontSize: 15, lineHeight: 1.65,
          // Manager view downplays inline citations — still visible but muted
          // because a CEO doesn't care about [^src_3], they care about the gist.
        }}
      >
        {report.exec_summary_md ? (
          <MarkdownInline body={report.exec_summary_md} citations={citations} />
        ) : (
          <div className="faint" style={{ fontStyle: "italic" }}>
            Aucune synthèse manager générée pour ce rapport.
          </div>
        )}
      </div>
      <div
        style={{
          marginTop: 28, padding: 14, fontSize: 12.5, lineHeight: 1.5,
          background: "var(--surface)", border: "1px solid var(--border-subtle)",
          borderRadius: 8, color: "var(--text-faint)",
        }}
      >
        Pour le détail par moteur, les pénalités exactes et les références
        normatives → bascule sur <b>Vue technique</b> en haut de page.
      </div>
    </div>
  );
}

function TechnicalBody({
  report, citations,
}: { report: ReportDTO; citations: Map<string, CitationDTO> }) {
  // Technical view: per-engine sections, every claim cited.
  return (
    <div style={{ padding: "18px 22px" }}>
      <div
        style={{
          fontSize: 10.5, textTransform: "uppercase", letterSpacing: "0.08em",
          color: "var(--success)", marginBottom: 10, fontWeight: 600,
        }}
      >
        Vue technique · classifiée par moteur, sourcée
      </div>
      <div className="markdown-body" style={{ fontSize: 13.5, lineHeight: 1.6 }}>
        <MarkdownInline body={report.body_md} citations={citations} />
      </div>
    </div>
  );
}

function citationsSubtitle(cites: CitationDTO[]): string {
  if (cites.length === 0) return "Aucune citation";
  const scan = cites.filter((c) => c.source_type === "scan_run").length;
  const know = cites.filter((c) => c.source_type === "knowledge").length;
  const web = cites.filter((c) => c.source_type === "web").length;
  const parts: string[] = [];
  if (scan > 0) parts.push(`${scan} données scan`);
  if (know > 0) parts.push(`${know} standard${know > 1 ? "s" : ""}`);
  if (web > 0) parts.push(`${web} web`);
  return parts.join(" · ");
}

function CitationRow({ cite }: { cite: CitationDTO }) {
  const tone = citationTone(cite.source_type);
  const Wrapper: React.ElementType = cite.url ? "a" : "div";
  return (
    <Wrapper
      href={cite.url ?? undefined}
      target={cite.url ? "_blank" : undefined}
      rel={cite.url ? "noopener noreferrer" : undefined}
      style={{
        display: "flex",
        alignItems: "center",
        gap: 8,
        padding: "8px 0",
        borderBottom: "1px solid var(--border-subtle)",
        textDecoration: "none",
        color: "inherit",
        cursor: cite.url ? "pointer" : "default",
      }}
      title={cite.url ?? undefined}
    >
      <Pill variant={tone.pillVariant}>{tone.shortLabel}</Pill>
      <div style={{ flex: 1, minWidth: 0 }}>
        <div className={cite.source_type === "scan_run" ? "mono" : ""} style={{ fontSize: 12, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
          {cite.label}
        </div>
        {cite.url && (
          <div className="faint" style={{ fontSize: 10.5, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
            {cite.url}
          </div>
        )}
      </div>
      {cite.url && <Icon name="external" size={11} className="faint" />}
    </Wrapper>
  );
}

function citationTone(source: string): { pillVariant: "ai" | "success" | "warning" | "human"; shortLabel: string } {
  switch (source) {
    case "knowledge":
      return { pillVariant: "success", shortLabel: "std" };
    case "web":
      return { pillVariant: "warning", shortLabel: "web" };
    case "scan_run":
    default:
      return { pillVariant: "human", shortLabel: "scan" };
  }
}

// Renders MD where `[^src_N]` becomes a clickable pill that highlights the
// matching row in the right-hand citations card.
function MarkdownInline({
  body, citations,
}: { body: string; citations: Map<string, CitationDTO> }) {
  // Replace each `[^src_N]` with a unicode-safe placeholder that ReactMarkdown
  // will then turn back into JSX via custom renderer. Simpler: rewrite the
  // body to HTML-style `<sup>` tags via a string transform, then let
  // ReactMarkdown render them.
  // We use a regex split + intersperse approach in a custom paragraph renderer.

  const segments = splitWithCitations(body, citations);
  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm]}
      components={{
        // Walk text nodes and replace markers. ReactMarkdown calls our
        // `text` handler with strings — but it's not in the components map,
        // so we hook at the `p` level instead and process its string children.
        // For nested inline contexts (li, em, etc.) the user can still read
        // the raw [^src_N] marker, which is acceptable degradation.
        p({ children, ...props }) {
          return <p {...props}>{renderInlineCitations(children, citations)}</p>;
        },
        li({ children, ...props }) {
          return <li {...props}>{renderInlineCitations(children, citations)}</li>;
        },
      }}
    >
      {/* We pass body as-is so MD structure (lists, headings) is preserved */}
      {body}
    </ReactMarkdown>
  );
  // segments unused — kept for clarity if we later switch strategies
  void segments;
}

function splitWithCitations(_body: string, _citations: Map<string, CitationDTO>) {
  return null; // placeholder — see renderInlineCitations below
}

// Walk react children, splitting any string on citation markers and
// replacing each with a citation chip. Markers match all 3 namespaces.
function renderInlineCitations(
  children: React.ReactNode,
  citations: Map<string, CitationDTO>,
): React.ReactNode {
  const out: React.ReactNode[] = [];
  // Same regex as backend report_service._CITATION_RE — keep in sync.
  const re = /\[\^((?:src|web)_\d+|ref_[a-z0-9_]+)\]/g;
  function processString(s: string) {
    let last = 0;
    let m;
    while ((m = re.exec(s)) !== null) {
      if (m.index > last) out.push(s.slice(last, m.index));
      const marker = m[1];
      const cite = citations.get(marker);
      out.push(
        <CitationChip key={`${marker}-${out.length}`} marker={marker} cite={cite} />,
      );
      last = m.index + m[0].length;
    }
    if (last < s.length) out.push(s.slice(last));
  }
  function walk(node: React.ReactNode) {
    if (typeof node === "string") {
      processString(node);
    } else if (Array.isArray(node)) {
      node.forEach(walk);
    } else {
      out.push(node);
    }
  }
  walk(children);
  return out;
}

function CitationChip({ marker, cite }: { marker: string; cite?: CitationDTO }) {
  // Pick a colour based on source kind so the reader scans them visually:
  // scan = AI tone (purple), knowledge = success (green), web = warning (amber).
  const palette = chipPalette(cite?.source_type);
  const display = chipDisplay(marker);
  const title = cite ? `${cite.label}${cite.url ? ` — ${cite.url}` : ""}` : marker;
  const inner = (
    <sup
      title={title}
      style={{
        display: "inline-block",
        marginLeft: 2,
        padding: "0 5px",
        fontSize: 10,
        fontWeight: 600,
        color: palette.fg,
        background: palette.bg,
        border: `1px solid ${palette.border}`,
        borderRadius: 4,
        cursor: cite?.url ? "pointer" : "help",
        verticalAlign: "super",
        lineHeight: 1.3,
        textDecoration: "none",
      }}
    >
      {display}
    </sup>
  );
  if (cite?.url) {
    return (
      <a
        href={cite.url}
        target="_blank"
        rel="noopener noreferrer"
        style={{ textDecoration: "none" }}
      >
        {inner}
      </a>
    );
  }
  return inner;
}

function chipPalette(source: string | undefined) {
  switch (source) {
    case "knowledge":
      return { fg: "var(--success)", bg: "rgba(34,197,94,0.08)", border: "rgba(34,197,94,0.35)" };
    case "web":
      return { fg: "var(--warning)", bg: "rgba(234,179,8,0.08)", border: "rgba(234,179,8,0.35)" };
    case "scan_run":
    default:
      return { fg: "var(--ai)", bg: "var(--ai-bg)", border: "var(--ai-border)" };
  }
}

// Compact label inside the chip. `src_3` -> "3", `web_1` -> "w1",
// `ref_dmarc_2` -> "dmarc·2" so the topic stays visible at a glance.
function chipDisplay(marker: string): string {
  if (marker.startsWith("src_")) return marker.slice(4);
  if (marker.startsWith("web_")) return `w${marker.slice(4)}`;
  if (marker.startsWith("ref_")) {
    const rest = marker.slice(4); // "dmarc_2"
    const lastUnderscore = rest.lastIndexOf("_");
    if (lastUnderscore > 0) {
      const topic = rest.slice(0, lastUnderscore);
      const idx = rest.slice(lastUnderscore + 1);
      return `${topic}·${idx}`;
    }
    return rest;
  }
  return marker;
}
