// App shell: route map + auth-gated chrome (sidebar/topbar/copilot).
// Public routes (landing, auth, onboarding/policy*) render full-bleed.
// Protected routes render inside <AppShell/>.
import { useEffect, useState, type ReactElement } from "react";
import {
  Navigate,
  Outlet,
  Route,
  Routes,
  useLocation,
} from "react-router-dom";

import { useApp } from "@/lib/AppContext";
import { tryRestoreSession, useAuthStore } from "@/lib/auth";
import { SplashLoader, TopProgress } from "@/components/Loader";

import { Sidebar } from "@/components/chrome/Sidebar";
import { Topbar } from "@/components/chrome/Topbar";
import { Copilot } from "@/components/chrome/Copilot";
import { CopilotFab } from "@/components/chrome/CopilotFab";

import { Landing } from "@/features/landing/Landing";
import { Login } from "@/features/auth/Login";
import { Register } from "@/features/auth/Register";
import { Mfa } from "@/features/auth/Mfa";
import { VerifyEmail } from "@/features/auth/VerifyEmail";
import { ForgotPassword } from "@/features/auth/ForgotPassword";
import { ResetPassword } from "@/features/auth/ResetPassword";
import { AcceptInvitation } from "@/features/auth/AcceptInvitation";

import { ChoosePlan } from "@/features/onboarding/ChoosePlan";
import { SecurityPolicy } from "@/features/onboarding/SecurityPolicy";
import { OnboardingTour } from "@/features/onboarding/OnboardingTour";

import { Dashboard } from "@/features/dashboard/Dashboard";
import { TargetDetail } from "@/features/target/TargetDetail";
import { TargetsList } from "@/features/target/TargetsList";
import { LaunchScan } from "@/features/scan/LaunchScan";
import { ScanProgress } from "@/features/scan/ScanProgress";
import { ScansList } from "@/features/scan/ScansList";
import { ScanReport } from "@/features/scan/ScanReport";
import { ScanChat } from "@/features/scan/ScanChat";
import { EngineResults } from "@/features/scan/EngineResults";
// AiReport supprimé : /reports/current était une route orpheline mockée,
// remplacée par /scans/:id/report (réelle, par scan).
import { EntityGraph } from "@/features/graph/EntityGraph";
import { Assets } from "@/features/inventory/Assets";
import { OsintFramework } from "@/features/framework/OsintFramework";
import { Team } from "@/features/team/Team";
import { Settings } from "@/features/settings/Settings";
import { PlatformAdmin } from "@/features/admin/PlatformAdmin";

export function App() {
  const [splashShown, setSplashShown] = useState(true);
  const [hydrating, setHydrating] = useState(true);
  const [transitioning, setTransitioning] = useState(false);
  const loc = useLocation();

  // Boot hydration: if a refresh token was persisted, try to swap it for a
  // fresh access token + load `me` BEFORE the route guards evaluate.
  // Otherwise a hard reload bounces the user to /login even when their
  // refresh is still valid.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        await tryRestoreSession();
      } finally {
        if (!cancelled) setHydrating(false);
      }
    })();
    return () => { cancelled = true; };
  }, []);

  // Briefly flash the top progress bar on route changes — the same
  // 600ms cue the design prototype used between view switches.
  useEffect(() => {
    setTransitioning(true);
    const t = setTimeout(() => setTransitioning(false), 600);
    return () => clearTimeout(t);
  }, [loc.pathname]);

  // Keep the splash up until BOTH the timed splash animation finishes AND
  // the session restore attempt resolves. Whichever lasts longer wins.
  const showSplash = splashShown || hydrating;

  // While the session is being restored, render NOTHING but the splash —
  // otherwise the route guards would fire their redirect to /login before
  // the access token lands in the store, and the user would land there
  // when the splash drops.
  if (hydrating) {
    return <SplashLoader onDone={() => { /* splash drives nothing during hydration */ }} />;
  }

  return (
    <>
      {showSplash && <SplashLoader onDone={() => setSplashShown(false)} />}
      <TopProgress active={transitioning} />

      <Routes>
        {/* Public */}
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/mfa" element={<Mfa />} />
        <Route path="/verify-email" element={<VerifyEmail />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password" element={<ResetPassword />} />
        <Route path="/accept-invitation" element={<AcceptInvitation />} />

        {/* Onboarding (auth required) */}
        <Route
          path="/onboarding/plan"
          element={
            <RequireAuth>
              <ChoosePlan />
            </RequireAuth>
          }
        />
        <Route
          path="/onboarding/policy"
          element={
            <RequireAuth>
              <SecurityPolicy />
            </RequireAuth>
          }
        />
        <Route
          path="/onboarding/tour"
          element={
            <RequireAuth>
              <TourWithDashboard />
            </RequireAuth>
          }
        />

        {/* Protected app shell — RequirePolicySigned blocks every feature
            until the org has signed the current charter version. */}
        <Route
          element={
            <RequireAuth>
              <RequirePolicySigned>
                <AppShell />
              </RequirePolicySigned>
            </RequireAuth>
          }
        >
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/targets" element={<TargetsList />} />
          <Route path="/targets/:id" element={<TargetDetail />} />
          <Route path="/scans" element={<ScansList />} />
          <Route path="/scans/new" element={<LaunchScan />} />
          <Route path="/scans/:id" element={<ScanProgress />} />
          <Route path="/scans/:id/report" element={<ScanReport />} />
          <Route path="/scans/:id/chat" element={<ScanChat />} />
          <Route path="/scans/:id/engines/:engine" element={<EngineResults />} />
          {/* /reports/current retiré — orphelin mocké. Les rapports vivent
              désormais sous /scans/:id/report (un rapport par scan, réel). */}
          <Route path="/graph" element={<EntityGraph />} />
          <Route path="/inventory" element={<Assets />} />
          <Route path="/framework" element={<OsintFramework />} />
          <Route path="/settings/team" element={<Team />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="/admin" element={<PlatformAdmin />} />
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </>
  );
}

// ----------------------------------------------------------------------

function RequireAuth({ children }: { children: ReactElement }) {
  // TEMP dev bypass — same caveat as before. Remove before shipping.
  const bypass = import.meta.env.DEV;
  const authed = useAuthStore((s) => !!s.accessToken);
  const loc = useLocation();
  if (!authed && !bypass) {
    return <Navigate to="/login" replace state={{ from: loc.pathname }} />;
  }
  return children;
}

// RequirePolicySigned — runs INSIDE RequireAuth on every protected route.
// Two reasons a user can be inside the app without a valid signature:
//   1. They registered before the platform required signing (legacy).
//   2. The policy version bumped → `needs_resign` flips true server-side.
// In both cases we hard-redirect to /onboarding/policy so they can't poke at
// any feature (scans, invites, etc.) until they've re-signed.
//
// The exemption list lets the policy screens themselves render — the redirect
// loop would otherwise be infinite. /settings is also exempt so users can
// still log out / read account info while in the "must sign" state.
const POLICY_EXEMPT_PATHS = new Set([
  "/onboarding/policy",
  "/onboarding/plan",
  "/settings",
]);

function RequirePolicySigned({ children }: { children: ReactElement }) {
  const me = useAuthStore((s) => s.me);
  const loc = useLocation();
  // No `me` yet (still hydrating after login) → render children; once `me`
  // lands the redirect will fire on next render if needed.
  if (!me) return children;
  if (POLICY_EXEMPT_PATHS.has(loc.pathname)) return children;
  const org = me.active_organization;
  if (!org) return children; // user with no org somehow — let other guards handle
  const needsSign = !org.policy_signed || org.needs_resign;
  if (needsSign) {
    return <Navigate to="/onboarding/policy" replace state={{ from: loc.pathname }} />;
  }
  return children;
}

// ----------------------------------------------------------------------
// Shell with sidebar + topbar wrapping nested routes.

function AppShell() {
  const app = useApp();
  const loc = useLocation();
  const t = app.t.side;

  // Map pathname → crumbs + copilot context label.
  const meta = pathMeta(loc.pathname, t);

  return (
    <div className={`app ${app.copilotOpen ? "copilot-open" : ""}`}>
      <Sidebar />
      <div className="main">
        <Topbar crumbs={meta.crumbs} />
        <div className="content">
          <div className="content-inner" key={loc.pathname}>
            <RouteOutlet />
          </div>
        </div>
      </div>
      {app.copilotOpen && (
        <Copilot onClose={() => app.setCopilotOpen(false)} context={meta.context} />
      )}
      {/* FAB stays mounted so the show-up animation re-runs after closing. */}
      <CopilotFab />
    </div>
  );
}

// React-Router 6 needs Outlet to render nested routes when using an element wrapper.
function RouteOutlet() {
  return <Outlet />;
}

// Breadcrumbs are kept generic per-route — the actual target/scan value
// shown in each page's own header is fetched from the API by that page.
// We deliberately don't show "acme.com" or any other identifier here:
// the breadcrumb doesn't have access to the page's data and a hardcoded
// placeholder would mislead users about what they're looking at.
function pathMeta(
  pathname: string,
  t: ReturnType<typeof useApp>["t"]["side"],
): { crumbs: string[]; context: string } {
  if (pathname.startsWith("/dashboard")) return { crumbs: [t.dashboard], context: t.dashboard };
  if (pathname.startsWith("/targets")) {
    if (pathname.length > "/targets".length) {
      return { crumbs: [t.targets, t.targets], context: t.targets };
    }
    return { crumbs: [t.targets], context: t.targets };
  }
  if (pathname.startsWith("/scans/new")) return { crumbs: [t.launch], context: t.launch };
  if (pathname.startsWith("/scans") && pathname.includes("/engines/"))
    return { crumbs: [t.scans, t.targets], context: t.scans };
  if (pathname.startsWith("/scans")) return { crumbs: [t.scans], context: t.scans };
  if (pathname.startsWith("/reports")) return { crumbs: [t.reports], context: t.reports };
  if (pathname.startsWith("/graph")) return { crumbs: [t.graph], context: t.graph };
  if (pathname.startsWith("/inventory")) return { crumbs: [t.inventory], context: t.inventory };
  if (pathname.startsWith("/framework")) return { crumbs: [t.framework], context: "Framework" };
  if (pathname.startsWith("/settings/team")) return { crumbs: [t.team], context: t.team };
  if (pathname.startsWith("/settings")) return { crumbs: [t.settings], context: t.settings };
  if (pathname.startsWith("/admin")) return { crumbs: [t.platform], context: t.platform };
  return { crumbs: [t.dashboard], context: t.dashboard };
}

// ----------------------------------------------------------------------
// /onboarding/tour renders the dashboard underneath the spotlight overlay.

function TourWithDashboard() {
  const app = useApp();
  const t = app.t.side;
  return (
    <div className={`app ${app.copilotOpen ? "copilot-open" : ""}`}>
      <Sidebar />
      <div className="main">
        <Topbar crumbs={[t.dashboard]} />
        <div className="content">
          <div className="content-inner">
            <Dashboard />
          </div>
        </div>
      </div>
      <OnboardingTour />
    </div>
  );
}