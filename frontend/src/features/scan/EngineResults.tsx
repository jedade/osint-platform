import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { Card, Pill, SevDot } from "@/components/UI";
import { api, ApiError } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { fetchEngines } from "@/lib/catalog";
import {
  RECORD_TYPE_EXPLAIN,
  TXT_KIND_EXPLAIN,
  assessDmarc,
  assessSpf,
} from "@/lib/dns-explainer";
import { activeOrgId } from "@/types/api";
import type {
  DnsOutput,
  DnsRecord,
  EngineDTO,
  ScanDetailDTO,
  ScanRunDTO,
  SubdomainsOutput,
  TargetDTO,
  TxtParsed,
  WhoisOutput,
} from "@/types/api";

// Per-engine results page. Today only one engine is rendered specially
// (recon.dns); other engines fall back to a generic JSON viewer. New engines
// just need a switch arm here when they ship.

export function EngineResults() {
  const { id: scanId, engine: engineSlug } = useParams<{ id: string; engine: string }>();
  const nav = useNavigate();
  const orgId = useAuthStore((s) => activeOrgId(s.me));

  const [detail, setDetail] = useState<ScanDetailDTO | null>(null);
  const [target, setTarget] = useState<TargetDTO | null>(null);
  const [engineMeta, setEngineMeta] = useState<EngineDTO | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!orgId || !scanId || !engineSlug) return;
    let cancelled = false;
    (async () => {
      try {
        const [d, engs] = await Promise.all([
          api<ScanDetailDTO>(`/orgs/${orgId}/scans/${scanId}`),
          fetchEngines(),
        ]);
        if (cancelled) return;
        setDetail(d);
        setEngineMeta(engs.find((e) => e.slug === engineSlug) ?? null);
        try {
          const t = await api<TargetDTO>(`/orgs/${orgId}/targets/${d.scan.target_id}`);
          if (!cancelled) setTarget(t);
        } catch { /* non-fatal */ }
      } catch (e) {
        if (!cancelled) {
          setError(e instanceof ApiError ? e.message : "Erreur de chargement");
        }
      }
    })();
    return () => { cancelled = true; };
  }, [orgId, scanId, engineSlug]);

  if (error) {
    return (
      <div className="card" style={{ padding: 18, color: "var(--danger)" }}>
        <Icon name="alert" size={13} /> {error}
      </div>
    );
  }
  if (!detail) {
    return (
      <div className="card" style={{ padding: 18, color: "var(--text-faint)" }}>Chargement…</div>
    );
  }

  const run = detail.runs.find((r) => r.engine_slug === engineSlug);
  if (!run) {
    return (
      <div className="card" style={{ padding: 18 }}>
        <Icon name="alert" size={13} /> Aucun run trouvé pour <span className="mono">{engineSlug}</span>.
      </div>
    );
  }

  const familyLabel = engineMeta?.family_slug ?? "—";
  const engineName = engineMeta?.name ?? run.engine_slug;

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="faint" style={{ fontSize: 12, marginBottom: 4 }}>
            <a style={{ cursor: "pointer", color: "var(--human)" }} onClick={() => nav(`/scans/${scanId}`)}>
              ← retour au scan
            </a>
            {" · "}
            <span className="mono">{target?.value ?? detail.scan.target_id.slice(0, 8)}</span>
            {" · "}
            <span>{familyLabel}</span>
          </div>
          <h1 className="page-title">{engineName}</h1>
          <div className="page-subtitle">
            {run.status === "done" && run.duration_ms != null && (
              <>Terminé en {(run.duration_ms / 1000).toFixed(1)}s · </>
            )}
            {(run.tools_called_json ?? []).length} outil
            {(run.tools_called_json ?? []).length > 1 ? "s" : ""} sollicité
            {(run.tools_called_json ?? []).length > 1 ? "s" : ""}
            {engineMeta?.passive_only && " · 100 % passif"}
          </div>
        </div>
      </div>

      {run.status !== "done" ? (
        <div className="card" style={{ padding: 18, fontSize: 13, color: "var(--text-faint)" }}>
          {run.status === "running" && "Le moteur tourne encore — reviens dans quelques secondes."}
          {run.status === "queued" && "Le moteur est en file d'attente."}
          {run.status === "skipped" && "Ce moteur a été ignoré pour ce scan."}
          {run.status === "failed" && (
            <span style={{ color: "var(--danger)" }}>
              <Icon name="alert" size={13} /> Échec : {run.error_msg ?? "raison inconnue"}
            </span>
          )}
        </div>
      ) : run.engine_slug === "dns" && run.normalized_output_json ? (
        <DnsView output={run.normalized_output_json as unknown as DnsOutput} />
      ) : run.engine_slug === "subdomains" && run.normalized_output_json ? (
        <SubdomainsView output={run.normalized_output_json as unknown as SubdomainsOutput} />
      ) : run.engine_slug === "whois" && run.normalized_output_json ? (
        <WhoisView output={run.normalized_output_json as unknown as WhoisOutput} />
      ) : (
        <GenericJsonView run={run} />
      )}
    </div>
  );
}

// ---- recon.dns specific renderer ------------------------------------------

function DnsView({ output }: { output: DnsOutput }) {
  // Group records by type for readability.
  const byType = new Map<string, DnsRecord[]>();
  for (const r of output.records) {
    const arr = byType.get(r.type) ?? [];
    arr.push(r);
    byType.set(r.type, arr);
  }
  const orderedTypes = ["A", "AAAA", "MX", "NS", "CNAME", "TXT", "SOA", "CAA"];
  const types = Array.from(byType.keys()).sort(
    (a, b) => orderedTypes.indexOf(a) - orderedTypes.indexOf(b),
  );

  const concordanceLevel = (rec: DnsRecord) => {
    const key = `${rec.type}:${rec.value.toLowerCase()}`;
    return (output.concordance[key] ?? []).length;
  };

  // Aggregate concordance stats so we can show a clear summary banner.
  const totalResolvers = output.resolvers_used.length;
  const fullyConcordantCount = output.records.filter((r) => concordanceLevel(r) >= totalResolvers && totalResolvers > 1).length;
  const partialCount = output.records.filter((r) => {
    const c = concordanceLevel(r);
    return c > 0 && (totalResolvers <= 1 || c < totalResolvers);
  }).length;

  return (
    <>
      <ConcordanceBanner
        resolvers={output.resolvers_used}
        records={output.records.length}
        fullyConcordant={fullyConcordantCount}
        partial={partialCount}
      />

      <div className="stat-grid" style={{ marginBottom: 18 }}>
        <Stat label="Enregistrements" value={String(output.records.length)} />
        <Stat label="Types détectés" value={String(types.length)} />
        <Stat label="Résolveurs interrogés" value={String(totalResolvers)} />
        <Stat label="TXT parsés" value={String(output.txt_analysis.length)} />
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 280px", gap: 14 }}>
        <Card
          title="Enregistrements DNS"
          subtitle="Cliquez une ligne pour comprendre le type"
        >
          <table className="tbl">
            <thead>
              <tr>
                <th>Type</th>
                <th>Valeur</th>
                <th>TTL</th>
                <th>Confirmation</th>
              </tr>
            </thead>
            <tbody>
              {types.flatMap((type) =>
                (byType.get(type) ?? []).map((r, i) => (
                  <DnsRecordRow
                    key={`${type}-${i}`}
                    record={r}
                    concordance={concordanceLevel(r)}
                    totalResolvers={totalResolvers}
                    resolvers={output.concordance[`${r.type}:${r.value.toLowerCase()}`] ?? []}
                  />
                )),
              )}
              {output.records.length === 0 && (
                <tr>
                  <td colSpan={4} style={{ textAlign: "center", padding: 20, color: "var(--text-faint)" }}>
                    Aucun enregistrement.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </Card>

        <div>
          <Card title="Résolveurs interrogés">
            <div style={{ padding: 14 }}>
              {output.resolvers_used.length === 0 && (
                <div className="faint" style={{ fontSize: 12 }}>aucun</div>
              )}
              {output.resolvers_used.map((slug) => (
                <div
                  key={slug}
                  style={{
                    display: "flex", justifyContent: "space-between", alignItems: "center",
                    padding: "7px 0", borderBottom: "1px solid var(--border-subtle)",
                  }}
                >
                  <div className="mono" style={{ fontSize: 12 }}>{prettyResolver(slug)}</div>
                  <SevDot sev="success" />
                </div>
              ))}
              <div className="faint" style={{ fontSize: 11, marginTop: 10, lineHeight: 1.5 }}>
                Plus de résolveurs = plus de garanties contre l'empoisonnement de cache
                ou la censure régionale.
              </div>
            </div>
          </Card>

          <Card title="Cible" style={{ marginTop: 14 }}>
            <div style={{ padding: 14, fontSize: 12 }}>
              <div className="mono" style={{ fontSize: 13, fontWeight: 500 }}>{output.target}</div>
              <div className="faint" style={{ marginTop: 4 }}>
                interrogé {new Date(output.queried_at).toLocaleString()}
              </div>
            </div>
          </Card>
        </div>
      </div>

      {output.txt_analysis.length > 0 && (
        <Card title="Analyse TXT" subtitle="SPF / DKIM / DMARC / MTA-STS — verdict par règle" style={{ marginTop: 14 }}>
          <div style={{ padding: 14, display: "grid", gap: 10 }}>
            {output.txt_analysis.map((t, i) => (
              <TxtCard key={i} parsed={t} />
            ))}
          </div>
        </Card>
      )}
    </>
  );
}

// ---- Concordance banner — explains the principle, then summarizes ---------

function ConcordanceBanner({
  resolvers, records, fullyConcordant, partial,
}: { resolvers: string[]; records: number; fullyConcordant: number; partial: number }) {
  const resolverNames = resolvers.map(prettyResolver).join(" + ");
  const allConcordant = records > 0 && fullyConcordant === records;
  const sev = allConcordant ? "success" : partial > 0 ? "warning" : "info";
  return (
    <div
      className="card"
      style={{
        padding: 14, marginBottom: 18,
        borderLeft: `3px solid ${sevColor(sev)}`,
        display: "flex", gap: 14, alignItems: "flex-start",
      }}
    >
      <Icon name="check" size={18} style={{ color: sevColor(sev), marginTop: 2 }} />
      <div style={{ flex: 1, fontSize: 13, lineHeight: 1.55 }}>
        <div style={{ fontWeight: 500, marginBottom: 4 }}>
          {resolvers.length} résolveur{resolvers.length > 1 ? "s" : ""} indépendant{resolvers.length > 1 ? "s" : ""} ont été interrogé{resolvers.length > 1 ? "s" : ""} : <span className="mono">{resolverNames || "—"}</span>
        </div>
        <div className="muted">
          {records === 0 ? (
            "Aucun enregistrement n'a été retourné."
          ) : allConcordant ? (
            <>
              <b>{fullyConcordant}/{records}</b> enregistrements sont confirmés par <b>tous les résolveurs</b> —
              fiabilité maximale, aucun doute de cache.
            </>
          ) : (
            <>
              <b>{fullyConcordant}/{records}</b> confirmés par tous, <b>{partial}/{records}</b> retournés par un sous-ensemble.
              Les écarts viennent souvent d'un TTL court ou d'un changement DNS récent.
            </>
          )}
        </div>
      </div>
    </div>
  );
}

// ---- DNS record row — clickable, expands to show the explainer ------------

function DnsRecordRow({
  record, concordance, totalResolvers, resolvers,
}: { record: DnsRecord; concordance: number; totalResolvers: number; resolvers: string[] }) {
  const [open, setOpen] = useState(false);
  const explain = RECORD_TYPE_EXPLAIN[record.type];
  const confLabel = totalResolvers <= 1
    ? "1 résolveur"
    : `${concordance}/${totalResolvers} résolveurs`;
  const confSev = concordance >= totalResolvers && totalResolvers > 1
    ? "success"
    : concordance >= 1
      ? "warning"
      : "neutral";

  return (
    <>
      <tr style={{ cursor: "pointer" }} onClick={() => setOpen(!open)}>
        <td>
          <Pill variant={typePillVariant(record.type)}>{record.type}</Pill>
        </td>
        <td className="mono" style={{ fontSize: 12, wordBreak: "break-all" }}>
          {record.value}
        </td>
        <td className="tabular faint" style={{ fontSize: 12 }}>
          {record.ttl ?? "—"}
        </td>
        <td>
          <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <SevDot sev={confSev} />
            <span className="tabular" style={{ fontSize: 12 }}>{confLabel}</span>
            <Icon
              name="chev-down"
              size={11}
              style={{ marginLeft: "auto", color: "var(--text-faint)", transform: open ? "rotate(180deg)" : "", transition: "transform 0.15s" }}
            />
          </div>
        </td>
      </tr>
      {open && explain && (
        <tr>
          <td colSpan={4} style={{ padding: 0, background: "var(--surface)" }}>
            <div style={{ padding: "12px 16px", fontSize: 12.5, lineHeight: 1.55 }}>
              <div style={{ fontWeight: 500, marginBottom: 4 }}>
                {record.type} — {explain.short}
              </div>
              <div className="muted" style={{ marginBottom: 10 }}>{explain.long}</div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14 }}>
                {explain.good_signals.length > 0 && (
                  <div>
                    <div className="faint" style={{ fontSize: 10.5, textTransform: "uppercase", letterSpacing: "0.05em", marginBottom: 4, color: "var(--success)" }}>
                      Signaux positifs
                    </div>
                    <ul style={{ margin: 0, paddingLeft: 16 }}>
                      {explain.good_signals.map((s, i) => <li key={i}>{s}</li>)}
                    </ul>
                  </div>
                )}
                {explain.bad_signals.length > 0 && (
                  <div>
                    <div className="faint" style={{ fontSize: 10.5, textTransform: "uppercase", letterSpacing: "0.05em", marginBottom: 4, color: "var(--warning)" }}>
                      Signaux d'alerte
                    </div>
                    <ul style={{ margin: 0, paddingLeft: 16 }}>
                      {explain.bad_signals.map((s, i) => <li key={i}>{s}</li>)}
                    </ul>
                  </div>
                )}
              </div>
              {resolvers.length > 0 && (
                <div className="faint" style={{ fontSize: 11, marginTop: 10 }}>
                  Confirmé par : {resolvers.map(prettyResolver).join(", ")}
                </div>
              )}
            </div>
          </td>
        </tr>
      )}
    </>
  );
}

function TxtCard({ parsed }: { parsed: TxtParsed }) {
  const explain = TXT_KIND_EXPLAIN[parsed.kind] ?? TXT_KIND_EXPLAIN.other;
  let verdict: { tone: "good" | "warn" | "bad"; note: string } | null = null;
  if (parsed.kind === "spf") verdict = assessSpf(parsed.parsed);
  if (parsed.kind === "dmarc") verdict = assessDmarc(parsed.parsed);

  const verdictColor =
    verdict?.tone === "good" ? "var(--success)"
      : verdict?.tone === "bad" ? "var(--danger)"
        : verdict?.tone === "warn" ? "var(--warning)"
          : "var(--text-faint)";

  return (
    <div
      style={{
        border: "1px solid var(--border-subtle)",
        borderRadius: 8, padding: 12,
        borderLeft: verdict ? `3px solid ${verdictColor}` : "1px solid var(--border-subtle)",
        background: "var(--ai-bg)",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6, flexWrap: "wrap" }}>
        <Pill variant="ai">{parsed.kind.toUpperCase()}</Pill>
        <span style={{ fontSize: 12.5, fontWeight: 500 }}>{explain.title}</span>
        {verdict && (
          <Pill
            variant={verdict.tone === "good" ? "success" : verdict.tone === "bad" ? "warning" : "default"}
            dot
          >
            {verdict.tone === "good" ? "OK" : verdict.tone === "bad" ? "à corriger" : "à vérifier"}
          </Pill>
        )}
      </div>
      <div className="faint" style={{ fontSize: 11.5, marginBottom: 8 }}>{explain.short}</div>
      {verdict && (
        <div style={{ fontSize: 12, marginBottom: 8, color: verdictColor, fontWeight: 500 }}>
          {verdict.note}
        </div>
      )}
      <div className="mono" style={{ fontSize: 11.5, color: "var(--text-faint)", marginBottom: 8, wordBreak: "break-all" }}>
        {parsed.raw}
      </div>
      {Object.keys(parsed.parsed).length > 0 && (
        <details>
          <summary style={{ fontSize: 11.5, cursor: "pointer", color: "var(--text-faint)" }}>
            Voir les champs parsés
          </summary>
          <pre
            style={{
              margin: "6px 0 0 0", padding: 8, fontSize: 11, background: "var(--surface)",
              border: "1px solid var(--border-subtle)", borderRadius: 6, overflow: "auto",
            }}
          >
            {JSON.stringify(parsed.parsed, null, 2)}
          </pre>
        </details>
      )}
    </div>
  );
}

// ---- Helpers ---------------------------------------------------------------

function prettyResolver(slug: string): string {
  switch (slug) {
    case "cloudflare_doh": return "Cloudflare DoH";
    case "google_doh": return "Google DoH";
    default: return slug;
  }
}

function sevColor(sev: "success" | "warning" | "info"): string {
  switch (sev) {
    case "success": return "var(--success)";
    case "warning": return "var(--warning)";
    default: return "var(--info, var(--human))";
  }
}

function typePillVariant(type: string): "human" | "ai" | "success" | "warning" | "default" {
  switch (type) {
    case "A":
    case "AAAA":
      return "human";
    case "MX": return "success";
    case "NS": return "default";
    case "TXT": return "ai";
    case "CNAME": return "warning";
    default: return "default";
  }
}

// ---- recon.subdomains specific renderer -----------------------------------

function SubdomainsView({ output }: { output: SubdomainsOutput }) {
  // Confidence tier per subdomain: number of distinct tools that returned it.
  // ≥ 2 = high (deterministic concordance), 1 = single source, 0 = inferred only.
  const totalTools = output.tools_used.length || 1;
  const fullyConcordant = output.subdomains.filter(
    (s) => s.sources.length >= 2,
  ).length;
  const singleSource = output.subdomains.filter(
    (s) => s.sources.length === 1,
  ).length;
  const wildcards = output.wildcard_count ?? output.subdomains.filter(
    (s) => s.value.startsWith("*."),
  ).length;

  return (
    <>
      <SubdomainsBanner
        toolsUsed={output.tools_used}
        total={output.subdomains.length}
        fullyConcordant={fullyConcordant}
        wildcards={wildcards}
      />

      <div className="stat-grid" style={{ marginBottom: 18 }}>
        <Stat label="Sous-domaines uniques" value={String(output.total_unique ?? output.subdomains.length)} />
        <Stat label="Confirmés ≥ 2 sources" value={String(fullyConcordant)} />
        <Stat label="Source unique" value={String(singleSource)} />
        <Stat label="Wildcards" value={String(wildcards)} />
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 280px", gap: 14 }}>
        <Card
          title={`Sous-domaines (${output.subdomains.length})`}
          subtitle="Concordance = nombre de sources qui ont confirmé l'entrée"
        >
          <table className="tbl">
            <thead>
              <tr>
                <th>Sous-domaine</th>
                <th>Confirmation</th>
                <th>Sources</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {output.subdomains.length === 0 ? (
                <tr>
                  <td colSpan={4} style={{ textAlign: "center", padding: 20, color: "var(--text-faint)" }}>
                    Aucun sous-domaine retourné par les sources interrogées.
                  </td>
                </tr>
              ) : (
                output.subdomains.map((s, i) => (
                  <SubdomainRow key={`${s.value}-${i}`} sub={s} totalTools={totalTools} />
                ))
              )}
            </tbody>
          </table>
        </Card>

        <div>
          <Card title="Sources interrogées">
            <div style={{ padding: 14 }}>
              {output.tools_used.length === 0 ? (
                <div className="faint" style={{ fontSize: 12 }}>aucune</div>
              ) : (
                output.tools_used.map((slug) => (
                  <div
                    key={slug}
                    style={{
                      display: "flex", justifyContent: "space-between", alignItems: "center",
                      padding: "7px 0", borderBottom: "1px solid var(--border-subtle)",
                    }}
                  >
                    <div className="mono" style={{ fontSize: 12 }}>{prettyToolName(slug)}</div>
                    <SevDot sev="success" />
                  </div>
                ))
              )}
              <div className="faint" style={{ fontSize: 11, marginTop: 10, lineHeight: 1.5 }}>
                Plus de sources orthogonales (CT logs, Wayback, passive-DNS) =
                plus de garanties qu'un sous-domaine existe réellement.
              </div>
            </div>
          </Card>

          <Card title="Cible" style={{ marginTop: 14 }}>
            <div style={{ padding: 14, fontSize: 12 }}>
              <div className="mono" style={{ fontSize: 13, fontWeight: 500 }}>{output.target}</div>
              <div className="faint" style={{ marginTop: 4 }}>
                interrogé {new Date(output.queried_at).toLocaleString()}
              </div>
            </div>
          </Card>
        </div>
      </div>
    </>
  );
}

function SubdomainsBanner({
  toolsUsed, total, fullyConcordant, wildcards,
}: { toolsUsed: string[]; total: number; fullyConcordant: number; wildcards: number }) {
  const sev = total === 0 ? "info" : fullyConcordant > 0 ? "success" : "warning";
  return (
    <div
      className="card"
      style={{
        padding: 14, marginBottom: 18,
        borderLeft: `3px solid ${sevColor(sev)}`,
        display: "flex", gap: 14, alignItems: "flex-start",
      }}
    >
      <Icon name="check" size={18} style={{ color: sevColor(sev), marginTop: 2 }} />
      <div style={{ flex: 1, fontSize: 13, lineHeight: 1.55 }}>
        <div style={{ fontWeight: 500, marginBottom: 4 }}>
          {toolsUsed.length} source{toolsUsed.length > 1 ? "s" : ""} interrogée{toolsUsed.length > 1 ? "s" : ""} :{" "}
          <span className="mono">{toolsUsed.map(prettyToolName).join(" + ") || "—"}</span>
        </div>
        <div className="muted">
          {total === 0 ? (
            "Aucun sous-domaine retourné — la cible n'est peut-être pas dans les CT logs / Wayback / OTX."
          ) : (
            <>
              <b>{total}</b> sous-domaine{total > 1 ? "s" : ""} unique{total > 1 ? "s" : ""},
              dont <b>{fullyConcordant}</b> confirmé{fullyConcordant > 1 ? "s" : ""} par ≥ 2 sources
              {wildcards > 0 && <> · <b>{wildcards}</b> wildcard{wildcards > 1 ? "s" : ""} (à surveiller)</>}
              .
            </>
          )}
        </div>
      </div>
    </div>
  );
}

function SubdomainRow({
  sub, totalTools,
}: { sub: { value: string; sources: string[] }; totalTools: number }) {
  const [open, setOpen] = useState(false);
  const confSev = sub.sources.length >= 2 ? "success" : sub.sources.length === 1 ? "warning" : "neutral";
  const isWildcard = sub.value.startsWith("*.");
  return (
    <>
      <tr style={{ cursor: "pointer" }} onClick={() => setOpen(!open)}>
        <td>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            {isWildcard && <Pill variant="warning">wildcard</Pill>}
            <span className="mono" style={{ fontSize: 12, wordBreak: "break-all" }}>{sub.value}</span>
          </div>
        </td>
        <td>
          <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <SevDot sev={confSev} />
            <span className="tabular" style={{ fontSize: 12 }}>
              {sub.sources.length}/{totalTools} source{totalTools > 1 ? "s" : ""}
            </span>
          </div>
        </td>
        <td>
          <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
            {sub.sources.slice(0, 3).map((s) => (
              <Pill key={s}>{prettyToolName(s)}</Pill>
            ))}
            {sub.sources.length > 3 && (
              <span className="faint" style={{ fontSize: 11 }}>+ {sub.sources.length - 3}</span>
            )}
          </div>
        </td>
        <td style={{ textAlign: "right" }}>
          <Icon
            name="chev-down" size={11}
            style={{ color: "var(--text-faint)", transform: open ? "rotate(180deg)" : "", transition: "transform 0.15s" }}
          />
        </td>
      </tr>
      {open && (
        <tr>
          <td colSpan={4} style={{ padding: 0, background: "var(--surface)" }}>
            <div style={{ padding: "12px 16px", fontSize: 12.5, lineHeight: 1.55 }}>
              <div style={{ fontWeight: 500, marginBottom: 4 }}>
                {isWildcard ? "Certificat wildcard" : "Sous-domaine confirmé"}
              </div>
              <div className="muted" style={{ marginBottom: 8 }}>
                {isWildcard
                  ? "Un wildcard `*.domaine.com` peut couvrir des actifs non répertoriés — vérifier l'inventaire des services qui l'utilisent."
                  : sub.sources.length >= 2
                    ? "Confirmé par plusieurs sources indépendantes — existence très probable."
                    : "Vu par une seule source — peut être un faux positif ou un sous-domaine éphémère."}
              </div>
              <div className="faint" style={{ fontSize: 11 }}>
                Sources : {sub.sources.map(prettyToolName).join(", ")}
              </div>
            </div>
          </td>
        </tr>
      )}
    </>
  );
}

function prettyToolName(slug: string): string {
  switch (slug) {
    case "crtsh": return "crt.sh";
    case "certspotter": return "CertSpotter";
    case "wayback": return "Wayback";
    case "alienvault_otx": return "AlienVault OTX";
    default: return slug;
  }
}

// ---- recon.whois specific renderer ----------------------------------------

function fmtDate(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString();
}

function daysUntil(iso: string | null): number | null {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  return Math.round((d.getTime() - Date.now()) / 86_400_000);
}

function WhoisView({ output }: { output: WhoisOutput }) {
  // "Empty / error" state: the registry returned nothing (domain not found or
  // RDAP server unreachable). The runner already handles the "loading" and
  // "failed run" states above; here we cover "ran but no data".
  if (!output.available) {
    return (
      <div
        className="card"
        style={{
          padding: 16,
          borderLeft: `3px solid ${sevColor("warning")}`,
          display: "flex",
          gap: 14,
          alignItems: "flex-start",
        }}
      >
        <Icon name="alert" size={18} style={{ color: sevColor("warning"), marginTop: 2 }} />
        <div style={{ flex: 1, fontSize: 13, lineHeight: 1.55 }}>
          <div style={{ fontWeight: 500, marginBottom: 4 }}>
            Aucune donnée WHOIS pour <span className="mono">{output.target}</span>
          </div>
          <div className="muted">
            {output.notes.length > 0
              ? output.notes.join(" · ")
              : "Le domaine est introuvable au registre, ou le serveur RDAP n'a pas répondu."}
          </div>
        </div>
      </div>
    );
  }

  const expiresInDays = daysUntil(output.expires_at);
  const expirySev =
    expiresInDays === null ? "info" : expiresInDays < 0 ? "warning" : expiresInDays < 30 ? "warning" : "success";

  return (
    <>
      <div
        className="card"
        style={{
          padding: 14,
          marginBottom: 18,
          borderLeft: `3px solid ${sevColor(output.privacy_protected ? "warning" : "success")}`,
          display: "flex",
          gap: 14,
          alignItems: "flex-start",
        }}
      >
        <Icon
          name="check"
          size={18}
          style={{ color: sevColor(output.privacy_protected ? "warning" : "success"), marginTop: 2 }}
        />
        <div style={{ flex: 1, fontSize: 13, lineHeight: 1.55 }}>
          <div style={{ fontWeight: 500, marginBottom: 4 }}>
            Enregistrement trouvé pour <span className="mono">{output.target}</span>
            {output.registrar && <> · registrar <b>{output.registrar}</b></>}
          </div>
          <div className="muted">
            {output.privacy_protected
              ? "Le titulaire est masqué (protection de la vie privée / RGPD) — les champs personnels ne sont pas divulgués par le registre."
              : "Données d'enregistrement publiques récupérées depuis le registre via RDAP (100 % passif)."}
          </div>
        </div>
      </div>

      <div className="stat-grid" style={{ marginBottom: 18 }}>
        <Stat label="Serveurs de noms" value={String(output.nameservers.length)} />
        <Stat label="Codes de statut" value={String(output.status_codes.length)} />
        <Stat
          label="Expiration"
          value={expiresInDays === null ? "—" : expiresInDays < 0 ? "expiré" : `${expiresInDays} j`}
        />
        <Stat label="Titulaire" value={output.privacy_protected ? "masqué" : output.registrant ? "public" : "—"} />
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 280px", gap: 14 }}>
        <Card title="Informations d'enregistrement" subtitle="Source : registre (RDAP)">
          <table className="tbl">
            <tbody>
              <WhoisRow label="Registrar" value={output.registrar} />
              <WhoisRow
                label="Titulaire"
                value={output.registrant}
                badge={output.privacy_protected ? "masqué (privacy)" : undefined}
              />
              <WhoisRow label="Création" value={fmtDate(output.created_at)} />
              <WhoisRow
                label="Expiration"
                value={fmtDate(output.expires_at)}
                sev={expirySev === "success" ? undefined : expirySev}
              />
              <WhoisRow label="Dernière mise à jour" value={fmtDate(output.updated_at)} />
            </tbody>
          </table>

          {output.status_codes.length > 0 && (
            <div style={{ padding: "12px 16px", borderTop: "1px solid var(--border-subtle)" }}>
              <div
                className="faint"
                style={{ fontSize: 10.5, textTransform: "uppercase", letterSpacing: "0.05em", marginBottom: 6 }}
              >
                Codes de statut du domaine
              </div>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                {output.status_codes.map((s) => (
                  <Pill key={s}>{s}</Pill>
                ))}
              </div>
            </div>
          )}
        </Card>

        <div>
          <Card title={`Serveurs de noms (${output.nameservers.length})`}>
            <div style={{ padding: 14 }}>
              {output.nameservers.length === 0 ? (
                <div className="faint" style={{ fontSize: 12 }}>aucun</div>
              ) : (
                output.nameservers.map((ns) => (
                  <div
                    key={ns}
                    className="mono"
                    style={{ fontSize: 12, padding: "6px 0", borderBottom: "1px solid var(--border-subtle)" }}
                  >
                    {ns}
                  </div>
                ))
              )}
            </div>
          </Card>

          <Card title="Cible" style={{ marginTop: 14 }}>
            <div style={{ padding: 14, fontSize: 12 }}>
              <div className="mono" style={{ fontSize: 13, fontWeight: 500 }}>{output.target}</div>
              <div className="faint" style={{ marginTop: 4 }}>
                interrogé {new Date(output.queried_at).toLocaleString()}
              </div>
            </div>
          </Card>
        </div>
      </div>

      {output.notes.length > 0 && (
        <div className="faint" style={{ fontSize: 11.5, marginTop: 12 }}>
          {output.notes.join(" · ")}
        </div>
      )}
    </>
  );
}

function WhoisRow({
  label, value, badge, sev,
}: {
  label: string;
  value: string | null;
  badge?: string;
  sev?: "warning" | "info";
}) {
  return (
    <tr>
      <td style={{ width: 200, color: "var(--text-faint)", fontSize: 12 }}>{label}</td>
      <td>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          {sev && <SevDot sev={sev === "warning" ? "warning" : "neutral"} />}
          <span className="mono" style={{ fontSize: 12, wordBreak: "break-all" }}>
            {value ?? "—"}
          </span>
          {badge && <Pill variant="warning">{badge}</Pill>}
        </div>
      </td>
    </tr>
  );
}

// ---- Generic fallback for engines without a dedicated renderer ------------

function GenericJsonView({ run }: { run: ScanRunDTO }) {
  return (
    <Card title="Sortie normalisée" subtitle="Aucun rendu dédié pour ce moteur — JSON brut">
      <pre
        style={{
          margin: 0, padding: 16, fontSize: 11.5, background: "var(--surface)",
          maxHeight: 560, overflow: "auto",
        }}
      >
        {JSON.stringify(run.normalized_output_json, null, 2)}
      </pre>
    </Card>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="stat">
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
    </div>
  );
}
