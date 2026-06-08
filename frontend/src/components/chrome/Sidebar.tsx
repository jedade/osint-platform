import { useNavigate, useLocation } from "react-router-dom";
import { Icon, type IconName } from "@/components/Icon";
import { useApp } from "@/lib/AppContext";
import { useAuthStore } from "@/lib/auth";
import { UserMenu } from "@/components/chrome/UserMenu";

interface SidebarItem {
  id: string;
  label: string;
  icon: IconName;
  to: string;
  badge?: string | number;
  badgeAi?: string;
  live?: boolean;
}

export function Sidebar() {
  const app = useApp();
  const t = app.t.side;
  const nav = useNavigate();
  const loc = useLocation();
  // Real org from the auth store — populated by /users/me after login.
  // When null (initial load before me lands) we show a discreet placeholder
  // rather than a fake org name.
  const me = useAuthStore((s) => s.me);
  const activeOrg = me?.active_organization;
  const orgName = activeOrg?.name ?? (app.lang === "en" ? "Loading…" : "Chargement…");
  const orgInitials = orgInitialsOf(activeOrg?.name);
  const orgRole = activeOrg?.role_slug ?? "—";
  const isPlatformAdmin = me?.is_platform_admin === true;

  const items: SidebarItem[] = [
    { id: "dashboard", label: t.dashboard, icon: "dashboard", to: "/dashboard" },
    { id: "launch", label: t.launch, icon: "scan", to: "/scans/new" },
    { id: "scans", label: t.scans, icon: "pulse", to: "/scans" },
    { id: "graph", label: t.graph, icon: "graph", to: "/graph" },
    { id: "assets", label: t.inventory, icon: "assets", to: "/inventory" },
    { id: "framework", label: t.framework, icon: "cmd", to: "/framework" },
  ];
  // Hide the platform-admin entry unless the user actually has the role —
  // showing it to regular members was misleading (they'd hit a useless page).
  const admin: SidebarItem[] = [
    { id: "team", label: t.team, icon: "team", to: "/settings/team" },
    { id: "settings", label: t.settings, icon: "settings", to: "/settings" },
    ...(isPlatformAdmin
      ? [{ id: "platform", label: t.platform, icon: "admin" as const, to: "/admin" }]
      : []),
  ];

  // Best-prefix match so /scans/new highlights "Lancer", not both "Lancer" and "Scans".
  const allTos = [...items, ...admin].map((i) => i.to);
  const bestMatch = allTos
    .filter((to) => loc.pathname === to || loc.pathname.startsWith(to + "/"))
    .sort((a, b) => b.length - a.length)[0];
  const active = (to: string) => to === bestMatch;

  return (
    <aside className="sidebar">
      <div
        className="brand brand-clickable"
        onClick={() => nav("/")}
        title={app.lang === "en" ? "Go to public landing" : "Aller à la page publique"}
      >
        <div className="brand-mark" />
        <div className="brand-name">OSINT<span className="ai-letters">IA</span></div>
      </div>

      <div
        className="org-switcher"
        title={activeOrg ? activeOrg.name : ""}
        onClick={() => nav("/settings")}
        style={{ cursor: "pointer" }}
      >
        <div className="org-avatar">{orgInitials}</div>
        <div className="org-meta">
          <div className="org-name">{orgName}</div>
          <div className="org-plan">{orgRole}</div>
        </div>
        <Icon name="chev-down" size={14} className="org-chevron" />
      </div>

      <nav className="nav">
        <div className="nav-section-title">{t.investigation}</div>
        {items.map((it) => (
          <div
            key={it.id}
            className={`nav-item ${active(it.to) ? "active" : ""}`}
            onClick={() => nav(it.to)}
          >
            <Icon name={it.icon} size={15} />
            <span>{it.label}</span>
            {it.live && (
              <span
                className="sev critical"
                style={{ marginLeft: "auto", boxShadow: "0 0 0 3px var(--critical-bg)" }}
              />
            )}
            {it.badge != null && !it.live && <span className="badge">{it.badge}</span>}
            {it.badgeAi && <span className="badge ai">{it.badgeAi}</span>}
          </div>
        ))}

        <div className="nav-section-title" style={{ marginTop: 18 }}>
          {t.organization}
        </div>
        {admin.map((it) => (
          <div
            key={it.id}
            className={`nav-item ${active(it.to) ? "active" : ""}`}
            onClick={() => nav(it.to)}
          >
            <Icon name={it.icon} size={15} />
            <span>{it.label}</span>
          </div>
        ))}
      </nav>

      <UserMenu />
    </aside>
  );
}

// 2-letter avatar from the org name: take initials of the first two words,
// fall back to the first two letters. Pure function — testable in isolation.
function orgInitialsOf(name: string | undefined): string {
  if (!name) return "—";
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "—";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[1][0]).toUpperCase();
}