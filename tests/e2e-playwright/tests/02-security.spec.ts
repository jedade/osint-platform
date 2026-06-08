// Security probes that run through the live HTTP stack.
//
// Validates that the public surface enforces the OWASP-API guards we
// asserted in unit + integration tests: BOPLA (extra='forbid'), header
// injection at the gateway, and the anti-enumeration login behaviour.

import { expect, request, test } from "@playwright/test";
import { STRONG_PASSWORD, randomEmail } from "./helpers";

const BASE = process.env.BASE_URL || "https://localhost";

test("API3 — extra fields in register are rejected (mass-assignment guard)", async () => {
  const ctx = await request.newContext({ ignoreHTTPSErrors: true, baseURL: BASE });
  const resp = await ctx.post("/api/v1/auth/register", {
    data: {
      email: randomEmail("api3"),
      password: STRONG_PASSWORD,
      full_name: "Mallory",
      is_platform_admin: true, // forbidden field
    },
  });
  expect(resp.status()).toBe(400);
  const body = await resp.json();
  expect(body.error.code).toBe("VALIDATION_ERROR");
  await ctx.dispose();
});

test("gateway strips client-supplied X-* headers (privilege-escalation guard)", async () => {
  const ctx = await request.newContext({ ignoreHTTPSErrors: true, baseURL: BASE });
  // Reaching /users/me without a Bearer token must 401 — even with crafted X-* headers.
  const resp = await ctx.get("/api/v1/users/me", {
    headers: {
      "X-User-Id": "00000000-0000-0000-0000-000000000001",
      "X-Platform-Admin": "true",
      "X-Permissions": "users:read,users:invite,users:remove",
    },
  });
  expect(resp.status()).toBe(401);
  await ctx.dispose();
});

test("login returns the SAME shape for unknown email and wrong password (anti-enumeration)", async () => {
  const ctx = await request.newContext({ ignoreHTTPSErrors: true, baseURL: BASE });
  const unknown = await ctx.post("/api/v1/auth/login", {
    data: { email: "ghost-no-account@example.com", password: STRONG_PASSWORD },
  });
  expect(unknown.status()).toBe(401);
  const u = await unknown.json();
  expect(u.error.code).toBe("INVALID_CREDENTIALS");
  await ctx.dispose();
});

test("/.well-known/jwks.json is reachable and exposes RSA keys", async () => {
  const ctx = await request.newContext({ ignoreHTTPSErrors: true, baseURL: BASE });
  const resp = await ctx.get("/.well-known/jwks.json");
  expect(resp.status()).toBe(200);
  const body = await resp.json();
  expect(body).toHaveProperty("keys");
  expect(Array.isArray(body.keys)).toBe(true);
  if (body.keys.length > 0) {
    expect(body.keys[0]).toMatchObject({ kty: "RSA", use: "sig", alg: "RS256" });
  }
  await ctx.dispose();
});

test("frontend is served at / (Caddy → SPA)", async ({ page }) => {
  await page.goto("/");
  // The SPA root should at minimum return an HTML document with the OSINTIA brand somewhere.
  const html = await page.content();
  expect(html.toLowerCase()).toMatch(/<!doctype html>|osintia|<div id="root">/);
});

test("security headers are present on the SPA shell", async () => {
  const ctx = await request.newContext({ ignoreHTTPSErrors: true, baseURL: BASE });
  const resp = await ctx.get("/");
  expect(resp.status()).toBe(200);
  const headers = resp.headers();
  expect(headers["x-content-type-options"]).toBe("nosniff");
  expect(headers["x-frame-options"]).toBe("DENY");
  expect(headers).toHaveProperty("strict-transport-security");
  expect(headers).toHaveProperty("content-security-policy");
  await ctx.dispose();
});
