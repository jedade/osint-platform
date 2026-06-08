import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { useApp } from "@/lib/AppContext";
import { logout } from "@/lib/auth";
import { useAuthStore } from "@/lib/auth";

export function UserMenu() {
  const app = useApp();
  const t = app.t.side;
  const nav = useNavigate();
  const me = useAuthStore((s) => s.me);
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function onDoc(e: MouseEvent) {
      if (ref.current && e.target instanceof Node && !ref.current.contains(e.target)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, [open]);

  // Authenticated user — real values from the auth store (populated by
  // /users/me). The component only mounts inside the authed AppShell, so
  // `me` should always be available; we still render a discreet fallback
  // for the millisecond between mount and hydration to avoid blank gaps.
  const displayName = me?.user.full_name ?? (app.lang === "en" ? "Loading…" : "Chargement…");
  const displayEmail = me?.user.email ?? "";
  const displayRole = me?.active_organization?.role_slug ?? "—";
  const initials = (me?.user.full_name ?? "?")
    .split(" ")
    .filter(Boolean)
    .map((w: string) => w[0])
    .slice(0, 2)
    .join("")
    .toUpperCase() || "?";

  async function doLogout() {
    setOpen(false);
    await logout();
    nav("/", { replace: true });
  }

  // "Replay tour" — the Dashboard component listens for this custom event and
  // opens the OnboardingTour overlay. We use a DOM event (rather than a
  // global store) because the tour is purely a Dashboard concern; this keeps
  // the dependency pointing one way (UserMenu → Dashboard via event bus).
  function replayTour() {
    setOpen(false);
    if (window.location.pathname !== "/dashboard") {
      nav("/dashboard");
    }
    // Fire after a tick so the Dashboard has mounted its event listener if we
    // just navigated to it.
    setTimeout(() => window.dispatchEvent(new Event("osintia:replay-tour")), 50);
  }

  return (
    <div className="sidebar-footer" ref={ref} style={{ position: "relative" }}>
      <div
        onClick={() => setOpen((v) => !v)}
        style={{ display: "flex", alignItems: "center", gap: 10, flex: 1, cursor: "pointer" }}
      >
        <div className="user-avatar">{initials}</div>
        <div className="user-meta">
          <div className="user-name">{displayName}</div>
          <div className="user-role">{displayRole}</div>
        </div>
        <Icon name="chev-down" size={14} className="muted" />
      </div>

      {open && (
        <div className="user-menu">
          <div className="user-menu-header">
            <div className="user-avatar">{initials}</div>
            <div>
              <div style={{ fontSize: 13, fontWeight: 500 }}>{displayName}</div>
              <div className="faint mono" style={{ fontSize: 11 }}>{displayEmail}</div>
            </div>
          </div>
          <div className="user-menu-item" onClick={() => { nav("/settings"); setOpen(false); }}>
            <Icon name="settings" size={14} /> {t.myAccount}
          </div>
          <div className="user-menu-item" onClick={() => { nav("/settings"); setOpen(false); }}>
            <Icon name="key" size={14} /> {t.viewBilling}
          </div>
          <div className="user-menu-item" onClick={replayTour}>
            <Icon name="sparkles" size={14} /> {app.lang === "en" ? "Replay tour" : "Refaire la visite"}
          </div>
          <div className="user-menu-sep" />
          <div className="user-menu-item user-menu-danger" onClick={doLogout}>
            <Icon name="external" size={14} /> {t.logout}
          </div>
        </div>
      )}
    </div>
  );
}