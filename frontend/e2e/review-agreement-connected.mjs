import { chromium } from "playwright";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const web = "http://127.0.0.1:3194";
const api = "http://127.0.0.1:8419";
const password = process.env.KUNDALI_SYNTHETIC_REVIEW_PASSWORD;
delete process.env.KUNDALI_SYNTHETIC_REVIEW_PASSWORD;
assert.ok(password);

const copy = {
  en: { heading: "Independent assessments", load: "Load", open: "Open blinded evidence", submit: "Record assessment" },
  ne: { heading: "स्वतन्त्र मूल्याङ्कन", load: "लोड गर्नुहोस्", open: "स्वतन्त्र समीक्षाको प्रमाण खोल्नुहोस्", submit: "मूल्याङ्कन अभिलेख गर्नुहोस्" },
};

async function signIn(browser, role, destination, locale) {
  const context = await browser.newContext({ locale, reducedMotion: "reduce" });
  await context.route("**/*", (route) => {
    return [web, api].includes(new URL(route.request().url()).origin) ? route.continue() : route.abort();
  });
  const page = await context.newPage();
  page.setDefaultTimeout(45_000);
  await page.goto(`${web}/login?redirect=${encodeURIComponent(destination)}`, { timeout: 85_000 });
  await page.locator("#login-email").fill(`paired-${role}@example.com`);
  await page.locator("#login-password").fill(password);
  await page.locator('form button[type="submit"]').click();
  await page.waitForURL((url) => url.pathname === destination, { timeout: 85_000 });
  if (locale === "ne") await page.getByRole("button", { name: "नेपाली", exact: true }).click();
  return page;
}

async function posted(page, ending, action, expected) {
  const waiting = page.waitForResponse((res) => res.url().endsWith(ending) && res.request().method() === "POST");
  await action();
  const response = await waiting;
  assert.equal(response.status(), expected);
  return response;
}

async function main() {
  const browser = await chromium.launch();
  try {
    for (const locale of ["en", "ne"]) {
      const page = await signIn(browser, "second", "/astrologer", locale);
      const t = copy[locale];
      const panel = page.getByRole("region", { name: t.heading, exact: true });
      await panel.getByRole("button", { name: t.load, exact: true }).click();
      const row = panel.getByText(locale === "en" ? "English" : "नेपाली", { exact: true }).locator("..");
      const result = await posted(page, "/claim", () => row.getByRole("button", { name: t.open }).click(), 200);
      const packet = await result.json();
      assert.deepEqual(Object.keys(packet).sort(), ["evidence", "evidence_sha256"]);
      assert.equal(packet.evidence.language, locale);
      await panel.locator('select[name="decision"]').selectOption(locale === "en" ? "verified" : "rejected");
      if (locale === "ne") await panel.locator('select[name="reason"]').selectOption("wrong_rule");
      await posted(page, "/decide", () => panel.getByRole("button", { name: t.submit }).click(), 204);
      await panel.getByRole("status").filter({ hasText: locale === "en" ? "Recorded" : "अभिलेख भयो" }).waitFor();
      await page.context().close();
      console.log(`${locale} connected blinded assessment passed`);
    }
    const admin = await signIn(browser, "admin", "/admin", "ne");
    const words = JSON.parse(await readFile(new URL("../src/i18n/admin.ne.json", import.meta.url), "utf8"));
    await admin.getByRole("button", { name: words.reviews, exact: true }).click();
    const panel = admin.getByRole("region", { name: "सहमति र असहमति", exact: true });
    await panel.getByRole("button", { name: "लोड गर्नुहोस्", exact: true }).click();
    await panel.locator('select[name="outcome"]').selectOption("inconclusive");
    await posted(admin, "/resolve", () => panel.getByRole("button", { name: "समाधान अभिलेख गर्नुहोस्" }).click(), 204);
    await panel.getByRole("status").filter({ hasText: "अभिलेख भयो" }).waitFor();
    console.log("Nepali Admin disagreement resolution and refreshed metrics passed");
  } finally {
    await browser.close();
  }
}

main().catch((error) => { console.error(error.message); process.exitCode = 1; });
