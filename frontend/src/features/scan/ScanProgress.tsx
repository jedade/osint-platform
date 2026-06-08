import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { Card, Pill } from "@/components/UI";
import { api, ApiError } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { fetchEngines } from "@/lib/catalog";
import { ScanTabs } from "@/features/scan/ScanTabs";
import { activeOrgId } from "@/types/api";
import type {
  EngineDTO,
  ScanDetailDTO,
  ScanRunDTO,
  ScanRunStatus,
  TargetDTO,
} from "@/types/api";

// Polls GET /orgs/{org_id}/scans/{scan_id} every 2s while the scan is alive.
// SSE will replace this in Sprint 2 — comment marks the seam.
const POLL_INTERVAL_MS = 2000;
// Scan status enum values come from the orchestrator (db/models.py ScanStatus).
const TERMINAL_STATUSES = new Set(["completed", "failed", "cancelled"]);

export function ScanProgress() {
  const { id: scanId } = useParams<{ id: string }>();
  const nav = useNavigate();
  const orgId = useAuthStore((s) => activeOrgId(s.me));

  const [detail, setDetail] = useState<ScanDetailDTO | null>(null);
  const [target, setTarget] = useState<TargetDTO | null>(null);
  const [engines, setEngines] = useState<Record<string, EngineDTO>>({});
  const [error, setError] = useState<string | null>(null);
  const pollTimer = useRef<number | null>(null);

  // Initial fetch + engines catalog (one-shot).
  useEffect(() => {
    if (!orgId || !scanId) return;
    let cancelled = false;
    (async () => {
      try {
        const engs = await fetchEngines();
        if (cancelled) return;
        const map: Record<string, EngineDTO> = {};
        for (const e of engs) map[e.slug] = e;
        setEngines(map);
      } catch {
        // catalogue non bloquant — on affiche les slugs bruts si besoin
      }
    })();
    return () => { cancelled = true; };
  }, [orgId, scanId]);

  // Poll loop — runs as long as the scan isn't terminal.
  useEffect(() => {
    if (!orgId || !scanId) return;
    let cancelled = false;

    async function tick() {
      try {
        const d = await api<ScanDetailDTO>(`/orgs/${orgId}/scans/${scanId}`);
        if (cancelled) return;
        setDetail(d);
        setError(null);
        // Lazily fetch target name once.
        if (!target && d.scan.target_id) {
          try {
            const t = await api<TargetDTO>(`/orgs/${orgId}/targets/${d.scan.target_id}`);
            if (!cancelled) setTarget(t);
          } catch { /* non-fatal */ }
        }
        if (TERMINAL_STATUSES.has(d.scan.status)) return; // stop polling
        pollTimer.current = window.setTimeout(tick, POLL_INTERVAL_MS);
      } catch (e) {
        if (cancelled) return;
        setError(e instanceof ApiError ? e.message : "Erreur de récupération du scan");
        // Retry once after a longer pause so we don't hammer a failing API.
        pollTimer.current = window.setTimeout(tick, POLL_INTERVAL_MS * 3);
      }
    }
    tick();
    return () => {
      cancelled = true;
      if (pollTimer.current !== null) window.clearTimeout(pollTimer.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [orgId, scanId]);

  if (!scanId) {
    return (
      <div className="card" style={{ padding: 18 }}>
        <Icon name="alert" size={13} /> Aucun scan référencé.
      </div>
    );
  }
  if (!detail) {
    return (
      <div>
        <div className="page-header">
          <h1 className="page-title mono">Scan…</h1>
        </div>
        <div className="card" style={{ padding: 18, fontSize: 13, color: "var(--text-faint)" }}>
          Chargement du scan…
          {error && (
            <div style={{ marginTop: 8, color: "var(--danger)" }}>{error}</div>
          )}
        </div>
      </div>
    );
  }

  const { scan, runs } = detail;
  const totalRuns = runs.length;
  const doneRuns = runs.filter((r) => r.status === "done").length;
  const failedRuns = runs.filter((r) => r.status === "failed").length;
  const runningRuns = runs.filter((r) => r.status === "running").length;
  const pendingRuns = runs.filter((r) => r.status === "queued").length;
  const skippedRuns = runs.filter((r) => r.status === "skipped").length;
  const progressPct = totalRuns === 0
    ? 0
    : ((doneRuns + failedRuns + skippedRuns) / totalRuns) * 100;
  const isTerminal = TERMINAL_STATUSES.has(scan.status);

  return (
    <div>
      <div className="page-header">
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 4 }}>
            <h1 className="page-title mono" style={{ fontSize: 22 }}>
              {target?.value ?? scan.target_id.slice(0, 8)}
            </h1>
            <Pill variant={statusPillVariant(scan.status)} dot>
              {statusLabel(scan.status)}
              {!isTerminal && " · live"}
            </Pill>
          </div>
          <div className="page-subtitle">
            {target ? `${target.type} · ` : ""}profil {scan.profile} · {totalRuns} moteur{totalRuns > 1 ? "s" : ""} sollicité{totalRuns > 1 ? "s" : ""}
            {scan.started_at && ` · démarré ${relativeTime(scan.started_at)}`}
          </div>
        </div>
        <div className="page-header-actions">
          {isTerminal && (
            <button className="btn primary sm" onClick={() => nav("/scans/new")}>
              <Icon name="scan" size={13} /> Nouveau scan
            </button>
          )}
        </div>
      </div>

      <ScanTabs scanId={scanId} />

      {error && (
        <div className="card" style={{ padding: 12, marginBottom: 14, color: "var(--warning)", fontSize: 13 }}>
          <Icon name="alert" size={13} /> {error}
        </div>
      )}

      <div className="card" style={{ padding: "18px 22px", marginBottom: 18 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 18, marginBottom: 14 }}>
          <div style={{ flex: 1 }}>
            <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 6 }}>
              <div style={{ fontSize: 13, fontWeight: 500 }}>Progression globale</div>
              <div className="tabular" style={{ fontSize: 13 }}>
                <b>{doneRuns + failedRuns}</b>
                <span className="faint"> / {totalRuns} moteurs terminés</span>
              </div>
            </div>
            <div className="progress" style={{ height: 6 }}>
              <div className="bar" style={{ width: `${progressPct}%` }} />
            </div>
            <div style={{ display: "flex", gap: 16, marginTop: 10, fontSize: 11.5, flexWrap: "wrap" }}>
              <span style={{ display: "flex", alignItems: "center", gap: 5 }}>
                <span className="sev success" style={{ boxShadow: "none" }} /> {doneRuns} ok
              </span>
              <span style={{ display: "flex", alignItems: "center", gap: 5 }}>
                <span className="sev info" style={{ boxShadow: "none" }} /> {runningRuns} en cours
              </span>
              <span style={{ display: "flex", alignItems: "center", gap: 5 }}>
                <span className="sev neutral" style={{ boxShadow: "none" }} /> {pendingRuns} en attente
              </span>
              {failedRuns > 0 && (
                <span style={{ display: "flex", alignItems: "center", gap: 5 }}>
                  <span className="sev critical" style={{ boxShadow: "none" }} /> {failedRuns} échec{failedRuns > 1 ? "s" : ""}
                </span>
              )}
              {!isTerminal && (
                <span style={{ marginLeft: "auto", color: "var(--text-faint)" }}>
                  Actualisation toutes les {POLL_INTERVAL_MS / 1000} s
                </span>
              )}
            </div>
          </div>
        </div>
      </div>

      <Card title="Moteurs · vue temps réel" subtitle="Cliquez sur un moteur terminé pour voir ses résultats">
        <div style={{ padding: 12, display: "grid", gridTemplateColumns: "repeat(2, 1fr)", gap: 10 }}>
          {runs.map((run) => (
            <EngineRunCard
              key={run.id}
              run={run}
              engine={engines[run.engine_slug]}
              onOpen={() => {
                if (run.status === "done") {
                  nav(`/scans/${scanId}/engines/${run.engine_slug}`);
                }
              }}
            />
          ))}
        </div>
      </Card>
    </div>
  );
}

// ---- Per-run card ----------------------------------------------------------

interface RunCardProps {
  run: ScanRunDTO;
  engine: EngineDTO | undefined;
  onOpen: () => void;
}

function EngineRunCard({ run, engine, onOpen }: RunCardProps) {
  const clickable = run.status === "done";
  return (
    <div
      className={`engine-card ${runCardClass(run.status)}`}
      onClick={onOpen}
      style={{ cursor: clickable ? "pointer" : "default" }}
    >
      <div className="engine-head">
        <RunStatusIcon status={run.status} />
        <span className="name">{engine?.name ?? run.engine_slug}</span>
        {run.status === "done" && run.duration_ms != null && (
          <span className="count tabular">{(run.duration_ms / 1000).toFixed(1)}s</span>
        )}
      </div>
      <div className="engine-tools">
        {run.status === "queued" && "en attente…"}
        {run.status === "running" && (
          <span style={{ color: "var(--human)" }}>interrogation des outils…</span>
        )}
        {run.status === "failed" && (
          <span style={{ color: "var(--danger)" }}>{run.error_msg ?? "échec"}</span>
        )}
        {run.status === "skipped" && (
          <span className="faint">moteur ignoré</span>
        )}
        {run.status === "done" && (
          <span>
            {engine
              ? engine.tools.map((t) => t.name).join(" · ")
              : `${(run.tools_called_json ?? []).length} outils`}
          </span>
        )}
      </div>
    </div>
  );
}

function RunStatusIcon({ status }: { status: ScanRunStatus }) {
  switch (status) {
    case "queued":
      return <span className="sev neutral" style={{ width: 6, height: 6, boxShadow: "none" }} />;
    case "running":
      return <span className="sev info" style={{ width: 6, height: 6, boxShadow: "none", animation: "think 1.5s infinite" }} />;
    case "done":
      return <Icon name="check" size={10} style={{ color: "var(--success)" }} />;
    case "failed":
      return <Icon name="alert" size={10} style={{ color: "var(--danger)" }} />;
    case "skipped":
      return <span className="sev neutral" style={{ width: 6, height: 6, boxShadow: "none", opacity: 0.5 }} />;
  }
}

function runCardClass(status: ScanRunStatus): string {
  switch (status) {
    case "queued": return "pending";
    case "running": return "running";
    case "done": return "done";
    case "failed": return "done"; // reuse done border so layout doesn't shift
    case "skipped": return "pending";
  }
}

// ---- Helpers ---------------------------------------------------------------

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

function statusPillVariant(s: string): "human" | "success" | "warning" | "default" {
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
  const then = new Date(iso).getTime();
  const diffMs = Date.now() - then;
  if (diffMs < 0) return "à l'instant";
  const s = Math.floor(diffMs / 1000);
  if (s < 60) return `il y a ${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `il y a ${m} min`;
  const h = Math.floor(m / 60);
  if (h < 24) return `il y a ${h} h`;
  return new Date(iso).toLocaleString();
}
