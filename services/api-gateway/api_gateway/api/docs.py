"""Aggregated documentation UIs.

The gateway exposes:
- `/api/openapi.json` — merged spec from all backends
- `/api/docs`         — Swagger UI
- `/api/redoc`        — ReDoc
- `/api/scalar`       — Scalar UI (modern, recommended by default)
"""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse

router = APIRouter(tags=["Documentation"])


@router.get("/api/openapi.json", include_in_schema=False)
async def openapi_json(request: Request) -> JSONResponse:
    document = await request.app.state.openapi_aggregator.get()
    return JSONResponse(content=document, headers={"Cache-Control": "public, max-age=300"})


_SWAGGER_HTML = """\
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <title>OSINT Platform API — Swagger</title>
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css">
  </head>
  <body>
    <div id="swagger-ui"></div>
    <script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
    <script>
      window.ui = SwaggerUIBundle({
        url: "/api/openapi.json",
        dom_id: "#swagger-ui",
        deepLinking: true,
        tryItOutEnabled: true,
        persistAuthorization: true,
        displayRequestDuration: true,
        filter: true,
        syntaxHighlight: { theme: "obsidian" },
      });
    </script>
  </body>
</html>
"""

_REDOC_HTML = """\
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <title>OSINT Platform API — ReDoc</title>
    <style>body { margin: 0; padding: 0; }</style>
  </head>
  <body>
    <div id="redoc-container"></div>
    <!-- Pinned to a known-good Redoc 2.x; `@next` randomly breaks the auto-init
         path when the <redoc> custom element is parsed before the bundle has
         declared it. Explicit Redoc.init avoids that race. -->
    <script src="https://cdn.jsdelivr.net/npm/redoc@2.5.2/bundles/redoc.standalone.js"></script>
    <script>
      Redoc.init(
        "/api/openapi.json",
        { hideDownloadButton: false, scrollYOffset: 0 },
        document.getElementById("redoc-container")
      );
    </script>
  </body>
</html>
"""

_SCALAR_HTML = """\
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <title>OSINT Platform API — Scalar</title>
  </head>
  <body>
    <script id="api-reference" data-url="/api/openapi.json"></script>
    <script src="https://cdn.jsdelivr.net/npm/@scalar/api-reference"></script>
  </body>
</html>
"""


# Swagger UI and ReDoc init themselves via inline <script> tags; Scalar relies
# on a Web Component that mutates the page after the CDN bundle loads. The
# global CSP enforces `script-src 'self' https://cdn.jsdelivr.net` which
# blocks BOTH inline init and some bundle features. We override the CSP on
# these three routes ONLY — they render API metadata (no user input, no
# session cookies, no XSS surface), so allowing 'unsafe-inline' here doesn't
# expand the real risk surface of the app.
_DOCS_CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
    "img-src 'self' data: https:; "
    "font-src 'self' data: https://cdn.jsdelivr.net https://fonts.gstatic.com; "
    "connect-src 'self'; "
    "worker-src 'self' blob:; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "object-src 'none'"
)

# COEP `require-corp` is dropped here too — Swagger UI fonts/icons sometimes
# load via redirects that strip CORP headers; the SecurityHeadersMiddleware
# uses `setdefault`, so an empty string + explicit set wins.
_DOCS_HEADERS = {
    "Content-Security-Policy": _DOCS_CSP,
    "Cross-Origin-Embedder-Policy": "unsafe-none",
}


@router.get("/api/docs", include_in_schema=False)
async def docs() -> HTMLResponse:
    return HTMLResponse(_SWAGGER_HTML, headers=_DOCS_HEADERS)


@router.get("/api/redoc", include_in_schema=False)
async def redoc() -> HTMLResponse:
    return HTMLResponse(_REDOC_HTML, headers=_DOCS_HEADERS)


@router.get("/api/scalar", include_in_schema=False)
async def scalar() -> HTMLResponse:
    return HTMLResponse(_SCALAR_HTML, headers=_DOCS_HEADERS)
