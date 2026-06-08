import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Icon } from "@/components/Icon";
import { Card, Pill } from "@/components/UI";
import { api, ApiError } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { ScanTabs } from "@/features/scan/ScanTabs";
import { activeOrgId } from "@/types/api";
import type {
  ChatMessageDTO,
  ChatSendResponse,
  ScanDetailDTO,
  TargetDTO,
} from "@/types/api";

// Conversation with the LLM about one specific scan.
// History is persisted server-side (chat_messages table) so the user can
// come back later and pick up where they left off.

const SUGGESTED_PROMPTS = [
  "Mon DMARC est-il correctement configuré ?",
  "Quels sont les risques les plus urgents à corriger ?",
  "Y a-t-il des sous-domaines suspects ?",
  "Comment durcir ma configuration DNS ?",
];

export function ScanChat() {
  const { id: scanId } = useParams<{ id: string }>();
  const nav = useNavigate();
  const orgId = useAuthStore((s) => activeOrgId(s.me));

  const [scan, setScan] = useState<ScanDetailDTO | null>(null);
  const [target, setTarget] = useState<TargetDTO | null>(null);
  const [messages, setMessages] = useState<ChatMessageDTO[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  // Fetch scan + target + chat history
  useEffect(() => {
    if (!orgId || !scanId) return;
    let cancelled = false;
    (async () => {
      try {
        const [d, msgs] = await Promise.all([
          api<ScanDetailDTO>(`/orgs/${orgId}/scans/${scanId}`),
          api<ChatMessageDTO[]>(`/orgs/${orgId}/scans/${scanId}/chat`),
        ]);
        if (cancelled) return;
        setScan(d);
        setMessages(msgs);
        try {
          const t = await api<TargetDTO>(`/orgs/${orgId}/targets/${d.scan.target_id}`);
          if (!cancelled) setTarget(t);
        } catch { /* non-fatal */ }
      } catch (e) {
        if (!cancelled) setError(e instanceof ApiError ? e.message : "Erreur de chargement");
      }
    })();
    return () => { cancelled = true; };
  }, [orgId, scanId]);

  // Auto-scroll to bottom when new messages arrive.
  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages.length, sending]);

  async function send(text?: string) {
    const message = (text ?? input).trim();
    if (!message || sending || !orgId || !scanId) return;
    setSending(true);
    setError(null);
    // Optimistic: drop the input so the user can type the next question.
    if (!text) setInput("");
    try {
      const resp = await api<ChatSendResponse, { message: string }>(
        `/orgs/${orgId}/scans/${scanId}/chat`,
        { method: "POST", body: { message } },
      );
      setMessages((m) => [...m, resp.user_message, resp.assistant_message]);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Erreur d'envoi");
      // Restore the input on error.
      if (!text) setInput(message);
    } finally {
      setSending(false);
    }
  }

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
          <h1 className="page-title">Discuter avec l'IA</h1>
          <div className="page-subtitle">
            L'IA voit uniquement les données du scan — aucune information personnelle ni technique d'attaque.
          </div>
        </div>
      </div>

      <ScanTabs scanId={scanId} />

      {error && (
        <div className="card" style={{ padding: 12, marginBottom: 14, color: "var(--danger)", fontSize: 13 }}>
          <Icon name="alert" size={13} /> {error}
        </div>
      )}

      <Card>
        <div
          ref={scrollRef}
          style={{
            padding: 16,
            display: "flex",
            flexDirection: "column",
            gap: 14,
            minHeight: 360,
            maxHeight: "60vh",
            overflowY: "auto",
          }}
        >
          {messages.length === 0 && !sending && (
            <EmptyChat onPick={(p) => send(p)} />
          )}
          {messages.map((m) => (
            <ChatBubble key={m.id} message={m} />
          ))}
          {sending && (
            <div style={{ display: "flex", gap: 10, alignItems: "center", color: "var(--text-faint)", fontSize: 12 }}>
              <span className="sev info" style={{ width: 6, height: 6, boxShadow: "none", animation: "think 1.5s infinite" }} />
              L'IA réfléchit…
            </div>
          )}
        </div>

        <div
          style={{
            borderTop: "1px solid var(--border-subtle)",
            padding: 12,
            display: "flex",
            gap: 8,
          }}
        >
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                send();
              }
            }}
            placeholder="Posez votre question (Entrée pour envoyer, Maj+Entrée pour aller à la ligne)…"
            rows={2}
            style={{
              flex: 1,
              padding: 10,
              background: "var(--surface)",
              border: "1px solid var(--border-subtle)",
              borderRadius: 8,
              color: "var(--text)",
              fontSize: 13,
              outline: "none",
              resize: "vertical",
              fontFamily: "inherit",
            }}
            disabled={sending}
          />
          <button
            className="btn primary"
            onClick={() => send()}
            disabled={sending || input.trim().length === 0}
            style={{ alignSelf: "flex-end" }}
          >
            <Icon name="send" size={13} />{" "}
            {sending ? "Envoi…" : "Envoyer"}
          </button>
        </div>
      </Card>
    </div>
  );
}

// ---- Sub-components --------------------------------------------------------

function EmptyChat({ onPick }: { onPick: (prompt: string) => void }) {
  return (
    <div style={{ padding: "20px 8px", textAlign: "center" }}>
      <Icon name="sparkles" size={28} className="faint" />
      <div style={{ fontSize: 14, fontWeight: 500, marginTop: 10 }}>
        Commencez la conversation
      </div>
      <div className="faint" style={{ fontSize: 12, marginTop: 4 }}>
        Quelques suggestions pour démarrer :
      </div>
      <div style={{ marginTop: 14, display: "flex", flexWrap: "wrap", gap: 6, justifyContent: "center" }}>
        {SUGGESTED_PROMPTS.map((p) => (
          <button
            key={p}
            className="btn sm"
            onClick={() => onPick(p)}
            style={{ fontSize: 11.5, maxWidth: 280 }}
          >
            {p}
          </button>
        ))}
      </div>
    </div>
  );
}

function ChatBubble({ message }: { message: ChatMessageDTO }) {
  const isUser = message.role === "user";
  return (
    <div
      style={{
        display: "flex",
        gap: 10,
        alignItems: "flex-start",
        flexDirection: isUser ? "row-reverse" : "row",
      }}
    >
      <div
        style={{
          width: 28,
          height: 28,
          flexShrink: 0,
          borderRadius: 14,
          display: "grid",
          placeItems: "center",
          fontSize: 11,
          fontWeight: 600,
          background: isUser ? "var(--human-bg)" : "var(--ai-bg)",
          color: isUser ? "var(--human)" : "var(--ai)",
          border: `1px solid ${isUser ? "var(--human-border, var(--border-subtle))" : "var(--ai-border)"}`,
        }}
      >
        {isUser ? "YOU" : "AI"}
      </div>
      <div
        style={{
          maxWidth: "82%",
          padding: "10px 14px",
          borderRadius: 10,
          background: isUser ? "var(--human-bg)" : "var(--surface)",
          border: `1px solid ${isUser ? "var(--human-border, var(--border-subtle))" : "var(--border-subtle)"}`,
          fontSize: 13.5,
          lineHeight: 1.55,
        }}
      >
        <div className="markdown-body">
          <ReactMarkdown remarkPlugins={[remarkGfm]}>{message.content_md}</ReactMarkdown>
        </div>
        {message.role === "assistant" && message.provider && (
          <div style={{ marginTop: 6, display: "flex", gap: 6, alignItems: "center" }}>
            <Pill variant="ai">{message.provider}</Pill>
            {message.latency_ms != null && (
              <span className="faint" style={{ fontSize: 10.5 }}>
                {(message.latency_ms / 1000).toFixed(1)}s
              </span>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
