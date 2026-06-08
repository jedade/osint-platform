# OSINTIA frontend

Vite + React 18 + TypeScript SPA, ported from the OSINTIA design handoff
(`design_handoff_osintia/`) and wired against the platform's auth + IAM
services through the api-gateway.

## Quick start

```bash
# from osint-platform/frontend
cp .env.example .env
npm install
npm run dev
# → http://localhost:5173 (Vite dev server)
```

The dev server proxies `/api/*` to `https://localhost` (the dev Caddy fronting
the api-gateway). Accept the self-signed cert warning on the first request.

## Scripts

- `npm run dev` — Vite dev server with HMR
- `npm run build` — type-check + production bundle to `dist/`
- `npm run preview` — serve the production bundle locally
- `npm run typecheck` — `tsc --noEmit` only

## Project layout

```
src/
├── App.tsx               # Route map + AppShell (sidebar + topbar)
├── main.tsx              # Entry point (mounts <App/>, hydrates CSS)
├── components/           # Shared UI primitives
│   ├── Icon.tsx          # Line-icon set
│   ├── UI.tsx            # Card, Pill, Sparkline, Cite, SevDot
│   ├── Loader.tsx        # SplashLoader + TopProgress
│   └── chrome/           # App-shell pieces (Sidebar, Topbar, Copilot, UserMenu)
├── features/             # By domain (one folder per screen family)
│   ├── landing/          # Public landing page (hero + globe + sections)
│   ├── auth/             # Login / Register / Mfa, all wired to /api/v1/auth/*
│   ├── onboarding/       # ChoosePlan, SecurityPolicy, OnboardingTour
│   ├── dashboard/
│   ├── target/
│   ├── scan/
│   ├── report/
│   ├── graph/
│   ├── inventory/
│   ├── framework/
│   ├── team/
│   ├── settings/
│   └── admin/
├── lib/
│   ├── api.ts            # fetch wrapper with bearer + single-flight refresh
│   ├── auth.ts           # zustand auth store + login/register/mfa/logout
│   ├── AppContext.tsx    # theme/lang/density/accent + copilot toggle
│   ├── mock-data.ts      # demo data for screens without API yet
│   └── continents.ts     # globe geometry
├── locales/i18n.ts       # FR + EN translation bundles
├── styles/               # styles.css, landing.css, framework.css (from design)
└── types/api.ts          # Pydantic-mirrored API DTOs
```

## API surface

| Screen | Backend | Status |
|---|---|---|
| Login | `POST /api/v1/auth/login` | wired |
| Register | `POST /api/v1/auth/register` | wired |
| MFA verify | `POST /api/v1/auth/mfa/verify` | wired |
| Logout | `POST /api/v1/auth/logout` | wired |
| Token refresh | `POST /api/v1/auth/refresh` | wired (auto, on 401) |
| Me | `GET /api/v1/auth/me` | wired (called on shell mount when added) |
| Settings → Team | `/api/v1/orgs/{id}/members`, `/invitations` | to wire (mock now) |
| Settings → Org | `/api/v1/orgs/{id}` | to wire (mock now) |
| Targets / Scans / Reports / Graph / Framework / Admin | _backend not yet built_ | mock data only |

The remaining screens render mock data from `lib/mock-data.ts`. As backend
endpoints land, replace the mock imports with `useQuery` hooks against the
real routes.

## Security notes

- Access token is held in memory only (Zustand store, not localStorage) so an
  XSS payload can't lift it.
- Refresh happens in a single-flight wrapper inside `lib/api.ts` so concurrent
  401s don't fire N parallel refresh calls.
- Cookies ride along `credentials: "include"`; the refresh token cookie should
  be issued `HttpOnly; Secure; SameSite=Lax` from the auth-service.
- `/api/*` is proxied to `https://localhost` in dev to keep the cookie origin
  consistent. In production both the SPA and the API gateway sit behind the
  same Caddy.
- The dev-mode `RequireAuth` bypass in `App.tsx` lets you preview protected
  screens without logging in. Remove it (or hard-code `bypass=false`) for any
  staging build.
- CSP is not configured here yet — Caddy serves the SPA and should inject
  `default-src 'self'; script-src 'self'; ...` headers. The design uses Google
  Fonts; self-host them or allow `fonts.googleapis.com fonts.gstatic.com` in
  the `font-src`/`style-src` directives.

## i18n

`src/locales/i18n.ts` carries FR + EN bundles with a strict TypeScript shape.
The current language lives in `AppContext` and is mirrored to
`<html data-lang=…>`. Toggle in the topbar (FR/EN button) or via the user
preferences (`?prefs.lang=`).

## Theme

Dark / light + density (compact/normal/spacious) + accent (4 hues) live in the
same context and persist via `localStorage["osintia.prefs"]`. The design
system is a pure CSS-variables system — no Tailwind, no CSS-in-JS, no theme
provider. The variable definitions are in `styles/styles.css`.

## Known gaps

- `Copilot` is still a local-only mock — wire to SSE when
  `/api/v1/copilot/conversations` lands.
- `SecurityPolicy` doesn't POST to `/policy/sign` yet; the backend endpoint
  doesn't exist. The TODO is marked in `features/onboarding/SecurityPolicy.tsx`.
- No tests yet. Add Playwright for auth-flow E2E before shipping.