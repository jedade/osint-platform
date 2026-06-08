// Shared helpers for Playwright tests.
//
// - `randomEmail()` generates a unique test address each run (no DB cleanup
//   between Playwright runs; the dev stack is the implicit fixture).
// - `verifyEmailFromMailHog()` polls MailHog's REST API to pull the latest
//   message and extract the verification token / MFA code from the HTML body.
import { request as pwRequest } from "@playwright/test";

const MAILHOG_BASE = process.env.MAILHOG_URL || "http://localhost:8025";

export function randomEmail(prefix = "e2e"): string {
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 7)}@example.com`;
}

export const STRONG_PASSWORD = "c0rrect-horse-battery-staple-9";

interface MailHogMessage {
  ID: string;
  Content: {
    Headers: { To?: string[]; Subject?: string[] };
    Body: string;
  };
  To: { Mailbox: string; Domain: string }[];
}

interface MailHogListResp {
  total: number;
  items: MailHogMessage[];
}

/** Wait until a message arrives for the given recipient, then return it. */
export async function waitForEmail(to: string, timeoutMs = 15_000): Promise<MailHogMessage> {
  const ctx = await pwRequest.newContext({ ignoreHTTPSErrors: true });
  const deadline = Date.now() + timeoutMs;
  try {
    while (Date.now() < deadline) {
      const resp = await ctx.get(`${MAILHOG_BASE}/api/v2/search?kind=to&query=${encodeURIComponent(to)}`);
      if (resp.ok()) {
        const data = (await resp.json()) as MailHogListResp;
        if (data.total > 0) return data.items[0];
      }
      await new Promise((r) => setTimeout(r, 500));
    }
    throw new Error(`No email arrived at ${to} within ${timeoutMs}ms`);
  } finally {
    await ctx.dispose();
  }
}

/** Extract the verification URL from the latest "Verify your email" mail. */
export async function extractVerificationLink(to: string): Promise<string> {
  const msg = await waitForEmail(to);
  const body = msg.Content.Body;
  // The template emits an absolute URL containing /api/v1/auth/verify-email?token=…
  const m = body.match(/https?:\/\/[^"\s]+\/api\/v1\/auth\/verify-email\?token=[A-Za-z0-9_-]+/);
  if (!m) throw new Error(`No verification link in email to ${to}`);
  return m[0];
}

/** Extract a 6-digit code (MFA or policy OTP) from the latest mail. */
export async function extractCode(to: string): Promise<string> {
  const msg = await waitForEmail(to);
  const body = msg.Content.Body;
  const m = body.match(/\b\d{6}\b/);
  if (!m) throw new Error(`No 6-digit code in email to ${to}`);
  return m[0];
}

/** Delete all MailHog messages — useful between tests to keep email searches clean. */
export async function clearMailHog(): Promise<void> {
  const ctx = await pwRequest.newContext({ ignoreHTTPSErrors: true });
  try {
    await ctx.delete(`${MAILHOG_BASE}/api/v1/messages`);
  } finally {
    await ctx.dispose();
  }
}
