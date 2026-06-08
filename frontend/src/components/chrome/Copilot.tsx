// Global OSINT Copilot — drawer chat against /api/v1/orgs/{id}/assistant/ask.
//
// This is intentionally NOT scoped to a scan (use /scans/:id/chat for that).
// History is kept in component state and re-sent on each turn — capped at
// 20 items by the backend. No DB persistence; closing the drawer drops the
// thread (by design, to keep the surface tiny).
//
// Opens via the bottom-right FAB and the topbar AI icon.
import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Icon } from "@/components/Icon";
import { Pill } from "@/components/UI";
import { api, ApiError } from "@/lib/api";
import { useApp } from "@/lib/AppContext";
import { useAuthStore } from "@/lib/auth";
import { activeOrgId } from "@/types/api";

export interface CopilotProps {
  onClose: () => void;
  /** Optional contextual hint shown as a subtitle (e.g. current page). */
  context?: string;
}

interface Msg {
  role: "user" | "assistant";
  content_md: string;
  provider?: string;
  latency_ms?: number;
}

interface AssistantResponse {
  content_md: string;
  provider: string;
  model: string;
  prompt_version: string;
  latency_ms: number;
}

const SUGGESTED = [
  "Comment durcir DMARC sur un domaine ?",
  "Quels moteurs OSINT sont passifs pour un audit pré-pentest ?",
  "Explique la concordance multi-résolveurs DNS",
  "Quelle politique CAA recommandes-tu ?",
];

export function Copilot({ onClose, context }: CopilotProps) {
  const app = useApp();
  const isEn = app.lang === "en";
  const orgId = useAuthStore((s) => activeOrgId(s.me));
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages.length, sending]);

  async function send(text?: string) {
    const message = (text ?? input).trim();
    if (!message || sending || !orgId) return;
    setError(null);
    setSending(true);
    if (!text) setInput("");
    // Optimistic: append the user message before the network call.
    const userMsg: Msg = { role: "user", content_md: message };
    const nextHistory = [...messages, userMsg];
    setMessages(nextHistory);
    try {
      const resp = await api<AssistantResponse, {
        message: string;
        history: { role: "user" | "assistant"; content_md: string }[];
      }>(`/orgs/${orgId}/assistant/ask`, {
        method: "POST",
        body: {
          message,
          // Send everything BEFORE the new user message; the new message is
          // the `message` field — sending it twice would confuse the model.
          history: messages.map((m) => ({ role: m.role, content_md: m.content_md })),
        },
      });
      setMessages([
        ...nextHistory,
        {
          role: "assistant",
          content_md: resp.content_md,
          provider: resp.provider,
          latency_ms: resp.latency_ms,
        },
      ]);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Erreur réseau");
      // Roll back the optimistic user message so they can retry.
      setMessages(messages);
      if (!text) setInput(message);
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="copilot">
      <div className="copilot-header">
        <div style={{ display: "flex", alignItems: "center", gap: 8, flex: 1 }}>
          <div className="ai-avatar active" style={{ width: 26, height: 26, fontSize: 9 }}>AI</div>
          <div>
            <div style={{ fontSize: 13, fontWeight: 600 }}>OSINTIA Copilot</div>
            <div className="faint" style={{ fontSize: 10.5 }}>
              {context
                ? (isEn ? `Context: ${context}` : `Contexte : ${context}`)
                : (isEn ? "Defensive OSINT & infra Q&A" : "OSINT défensif & infra")}
            </div>
          </div>
        </div>
        <button
          className="icon-btn"
          onClick={onClose}
          title={isEn ? "Close" : "Fermer"}
          style={{ marginLeft: "auto" }}
        >
          <Icon name="x" size={14} />
        </button>
      </div>

      <div ref={scrollRef} className="copilot-body" style={{ padding: 0 }}>
        {messages.length === 0 && !sending && (
          <div style={{ padding: "12px 16px" }}>
            <div className="faint" style={{ fontSize: 12, marginBottom: 10 }}>
              {isEn
                ? "Ask anything about OSINT, infra security, or the platform. No scan context — for that, use the per-scan chat."
                : "Posez n'importe quelle question sur l'OSINT, la sécurité infra ou l'usage de la plateforme. Pas de contexte de scan ici — pour ça, utilisez le chat du scan."}
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              {SUGGESTED.map((s) => (
                <button
                  key={s}
                  className="btn sm"
                  onClick={() => send(s)}
                  style={{
                    fontSize: 11.5, textAlign: "left", justifyContent: "flex-start",
                    whiteSpace: "normal", lineHeight: 1.4,
                  }}
                >
                  → {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m, i) => <CopilotBubble key={i} message={m} />)}

        {sending && (
          <div style={{ padding: "8px 16px", display: "flex", gap: 8, alignItems: "center", color: "var(--text-faint)", fontSize: 11.5 }}>
            <span className="sev info" style={{ width: 6, height: 6, boxShadow: "none", animation: "think 1.5s infinite" }} />
            {isEn ? "Thinking…" : "Réflexion…"}
          </div>
        )}

        {error && (
          <div
            style={{
              margin: "8px 16px", padding: 10, borderRadius: 6,
              background: "var(--danger-bg, rgba(255,0,0,0.08))",
              color: "var(--danger)", fontSize: 12,
            }}
          >
            <Icon name="alert" size={12} /> {error}
          </div>
        )}
      </div>

      <div className="copilot-footer">
        <div className="copilot-input">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                send();
              }
            }}
            placeholder={isEn ? "Ask anything…" : "Posez votre question…"}
            rows={2}
            disabled={sending}
          />
          <button
            className="btn primary sm"
            onClick={() => send()}
            disabled={sending || !input.trim()}
          >
            <Icon name="send" size={11} />
          </button>
        </div>
      </div>
    </div>
  );
}

function CopilotBubble({ message }: { message: Msg }) {
  const isUser = message.role === "user";
  return (
    <div
      style={{
        display: "flex", gap: 8, alignItems: "flex-start",
        flexDirection: isUser ? "row-reverse" : "row",
        padding: "8px 14px",
      }}
    >
      <div
        style={{
          width: 22, height: 22, flexShrink: 0, borderRadius: 11,
          display: "grid", placeItems: "center",
          fontSize: 9, fontWeight: 700,
          background: isUser ? "var(--human-bg)" : "var(--ai-bg)",
          color: isUser ? "var(--human)" : "var(--ai)",
          border: `1px solid ${isUser ? "var(--border-subtle)" : "var(--ai-border)"}`,
        }}
      >
        {isUser ? "YOU" : "AI"}
      </div>
      <div
        style={{
          maxWidth: "86%",
          padding: "8px 12px",
          borderRadius: 8,
          background: isUser ? "var(--human-bg)" : "var(--surface)",
          border: `1px solid ${isUser ? "var(--border-subtle)" : "var(--border-subtle)"}`,
          fontSize: 13, lineHeight: 1.5,
        }}
      >
        <div className="markdown-body">
          <ReactMarkdown remarkPlugins={[remarkGfm]}>{message.content_md}</ReactMarkdown>
        </div>
        {!isUser && message.provider && (
          <div style={{ marginTop: 4, display: "flex", gap: 6, alignItems: "center" }}>
            <Pill variant="ai">{message.provider}</Pill>
            {message.latency_ms != null && (
              <span className="faint" style={{ fontSize: 9.5 }}>
                {(message.latency_ms / 1000).toFixed(1)}s
              </span>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
