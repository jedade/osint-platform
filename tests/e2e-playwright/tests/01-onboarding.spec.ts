// Golden-path UI smoke test: register → verify email → login (MFA) → policy
// signing → land on dashboard. Runs against the live dev stack.

import { expect, request, test } from "@playwright/test";
import {
  STRONG_PASSWORD,
  clearMailHog,
  extractCode,
  extractVerificationLink,
  randomEmail,
} from "./helpers";

test.beforeEach(async () => {
  await clearMailHog();
});

test("full onboarding: register → verify → login+MFA → sign policy", async ({ page }) => {
  const email = randomEmail("onboard");

  // -- 1. Register from the UI ----------------------------------------------
  await page.goto("/register");
  await page.getByLabel(/email/i).fill(email);
  await page.getByLabel(/password/i).fill(STRONG_PASSWORD);
  await page.getByLabel(/full.?name|nom/i).fill("Playwright Tester");

  await page.getByRole("button", { name: /create|cr[ée]er/i }).click();

  // The SPA should now show a "check your email" state.
  await expect(page.getByText(/check.*email|v[ée]rifie.*email|inbox/i)).toBeVisible({ timeout: 10_000 });

  // -- 2. Confirm email via MailHog -----------------------------------------
  const verifyUrl = await extractVerificationLink(email);
  const ctx = await request.newContext({ ignoreHTTPSErrors: true });
  const verifyResp = await ctx.get(verifyUrl);
  expect(verifyResp.ok()).toBeTruthy();
  await ctx.dispose();

  // -- 3. Login (MFA required since policy not signed yet — but MFA is gated
  //       on the credentials.mfa_enabled flag which defaults FALSE for new
  //       accounts. So this test logs in AAL1 then hits the onboarding flow.) -
  await page.goto("/login");
  await page.getByLabel(/email/i).fill(email);
  await page.getByLabel(/password/i).fill(STRONG_PASSWORD);
  await page.getByRole("button", { name: /sign in|se connecter/i }).click();

  // Either we land on /onboarding/plan (AAL1, no MFA) or /mfa (MFA challenge).
  await page.waitForURL(/\/(onboarding|mfa|dashboard)/, { timeout: 15_000 });

  if (page.url().includes("/mfa")) {
    const code = await extractCode(email);
    await page.getByRole("textbox").first().fill(code);
    // Simple-shape MFA inputs may be split — fill each digit.
    const inputs = await page.locator('input[inputmode="numeric"], input[maxlength="1"]').all();
    if (inputs.length === 6) {
      for (let i = 0; i < 6; i++) await inputs[i].fill(code[i]);
    }
    await page.getByRole("button", { name: /verify|v[ée]rifier/i }).click();
    await page.waitForURL(/\/(onboarding|dashboard)/, { timeout: 10_000 });
  }

  // -- 4. Go through the policy step ----------------------------------------
  await page.goto("/onboarding/policy");
  // Switch to OTP-by-email mode (less brittle than typing the org name).
  const codeMode = page.getByRole("button", { name: /code|otp/i }).first();
  if (await codeMode.isVisible().catch(() => false)) {
    await codeMode.click();
  }

  // Click "Send code"
  const sendBtn = page.getByRole("button", { name: /envoyer|send/i }).first();
  if (await sendBtn.isVisible().catch(() => false)) {
    await sendBtn.click();
  }

  // Fetch the OTP from MailHog
  const otp = await extractCode(email);
  const otpInputs = await page.locator('input[inputmode="numeric"], input[maxlength="1"]').all();
  if (otpInputs.length >= 6) {
    for (let i = 0; i < 6; i++) await otpInputs[i].fill(otp[i]);
  } else {
    await page.getByRole("textbox").last().fill(otp);
  }

  await page.getByRole("button", { name: /confirm|sign|confirmer|signer/i }).first().click();

  // Should navigate to the tour / dashboard.
  await page.waitForURL(/\/(onboarding\/tour|dashboard)/, { timeout: 15_000 });
});
