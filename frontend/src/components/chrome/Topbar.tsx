import { Fragment } from "react";
import { Icon } from "@/components/Icon";
import { useApp } from "@/lib/AppContext";

export interface TopbarProps {
  crumbs: string[];
  alertsCount?: number;
}

export function Topbar({ crumbs, alertsCount = 3 }: TopbarProps) {
  const app = useApp();

  return (
    <div className="topbar">
      <div className="crumbs">
        {crumbs.map((c, i) => (
          <Fragment key={i}>
            {i > 0 && <Icon name="chev-right" size={12} className="sep" />}
            <span className={i === crumbs.length - 1 ? "current" : ""}>{c}</span>
          </Fragment>
        ))}
      </div>

      <div className="topbar-search">
        <Icon name="search" size={14} className="icon" />
        <input
          placeholder={
            app.lang === "en"
              ? "Search targets, findings, certificates…"
              : "Rechercher cibles, findings, certificats…"
          }
        />
        <span className="kbd">⌘K</span>
      </div>

      <div className="topbar-actions">
        <LangToggle />
        <button className="icon-btn" title="Light / Dark" onClick={app.toggleTheme}>
          <Icon name={app.theme === "dark" ? "sun" : "moon"} size={15} />
        </button>
        <button className="icon-btn" title="Notifications">
          <Icon name="bell" size={15} />
          {alertsCount > 0 && <span className="dot" />}
        </button>
        <button className="icon-btn" title="Historique">
          <Icon name="history" size={15} />
        </button>
        <div style={{ width: 1, height: 22, background: "var(--border-subtle)", margin: "0 4px" }} />
        <button
          className={`icon-btn ${app.copilotOpen ? "ai-trigger" : ""}`}
          onClick={() => app.setCopilotOpen((v) => !v)}
          title="Copilot IA (⌥+I)"
        >
          <Icon name="sparkles" size={15} />
        </button>
      </div>
    </div>
  );
}

export function LangToggle() {
  const app = useApp();
  return (
    <button
      className="icon-btn lang-toggle"
      onClick={() => app.setLang(app.lang === "fr" ? "en" : "fr")}
      title={app.lang === "en" ? "Switch to French" : "Passer en anglais"}
    >
      <span className="lang-label">{app.lang.toUpperCase()}</span>
    </button>
  );
}