import { useLocation, useNavigate } from "react-router-dom";
import { Icon, type IconName } from "@/components/Icon";

// Shared tab strip rendered at the top of every per-scan page so the user
// can jump between Aperçu / Rapport IA / Chat without losing context.

interface Tab {
  key: string;
  label: string;
  icon: IconName;
  to: (scanId: string) => string;
  match: (pathname: string, scanId: string) => boolean;
}

const TABS: Tab[] = [
  {
    key: "overview",
    label: "Aperçu",
    icon: "scan",
    to: (id) => `/scans/${id}`,
    match: (p, id) => p === `/scans/${id}`,
  },
  {
    key: "report",
    label: "Rapport IA",
    icon: "sparkles",
    to: (id) => `/scans/${id}/report`,
    match: (p, id) => p.startsWith(`/scans/${id}/report`),
  },
  {
    key: "chat",
    label: "Discuter avec l'IA",
    icon: "mail",
    to: (id) => `/scans/${id}/chat`,
    match: (p, id) => p.startsWith(`/scans/${id}/chat`),
  },
];

export function ScanTabs({ scanId }: { scanId: string }) {
  const loc = useLocation();
  const nav = useNavigate();
  return (
    <div
      style={{
        display: "flex",
        gap: 4,
        borderBottom: "1px solid var(--border-subtle)",
        marginBottom: 18,
      }}
    >
      {TABS.map((t) => {
        const active = t.match(loc.pathname, scanId);
        return (
          <button
            key={t.key}
            onClick={() => nav(t.to(scanId))}
            style={{
              padding: "10px 14px",
              fontSize: 13,
              display: "flex",
              alignItems: "center",
              gap: 6,
              border: "none",
              background: "transparent",
              cursor: "pointer",
              color: active ? "var(--text)" : "var(--text-faint)",
              fontWeight: active ? 500 : 400,
              borderBottom: active ? "2px solid var(--human)" : "2px solid transparent",
              marginBottom: -1,
            }}
          >
            <Icon name={t.icon} size={13} />
            {t.label}
          </button>
        );
      })}
    </div>
  );
}
