import { createHash } from "node:crypto";
import { chromium } from "playwright";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const web = "http://127.0.0.1:3198", api = "http://127.0.0.1:8423";
// Run against the dedicated local editorial service. Read the reader password from stdin.
const password = readFileSync(0, "utf8").trim();
assert.ok(password);
const records = [];
const pins = {
  en: {
    Mercury: "19ae8c24f06dc2c0c5eca041937365c69b8c7381336b7fe63e81139d47c15fd0",
    Jupiter: "b9c559d7a2ddc28bb3b687b2914b85bbbb67abf929504d131842e509ff1d6ccb",
  },
  ne: {
    Mercury: "63a52096af68fe6e38905579ce4245c5cc1b79cf649a40034870d910b3a79a21",
    Jupiter: "004539516359214b32ecf2bd21d01d957c74e5bc3853f1546fdef2d412f65ac5",
  },
};
let stage = "Chromium startup";
async function run() {
  const browser = await chromium.launch({ args: ["--no-proxy-server"] });
  try {
    for (const locale of ["en", "ne"]) {
      stage = locale + " local reader login";
      const context = await browser.newContext({ reducedMotion: "reduce" });
      try {
        await context.route("**/*", route =>
          [web, api].includes(new URL(route.request().url()).origin) ? route.continue() : route.abort()
        );
        const page = await context.newPage();
        const route = "/user/assistant";
        await page.goto(web + "/login?redirect=" + encodeURIComponent(route), { timeout: 90000 });
        await page.locator("#login-email").fill("editorial-reader@example.com");
        await page.locator("#login-password").fill(password);
        const login = page.waitForResponse(r => r.url() === web + "/api/auth/login", { timeout: 80000 });
        await page.locator('form button[type="submit"]').click();
        assert.equal((await login).status(), 200);
        await page.waitForURL(url => url.pathname === route, { timeout: 95000 });
        await page.goto(web + route + "?lang=" + locale, { timeout: 95000 });
        const input = page.locator("#chat-question");
        await input.waitFor({ timeout: 55000 });
        await page.waitForFunction(lang => document.documentElement.lang === lang, locale, { timeout: 20000 });
        // Input script and requested evidence language are independent.
        const questions = [
          ["Mercury", "What does Mercury symbolize in Jyotish?"],
          ["Jupiter", "What does Jupiter traditionally represent?"],
          ["Mercury", "बुधको प्रतीकात्मक अर्थ बुझाउनुहोस्।"],
          ["Jupiter", "बृहस्पतिले के जनाउँछ?"],
          ["Mercury", "Budh ko artha ke ho?"],
          ["Jupiter", "Brihaspati ko bhumika bujhaunus."],
          ["Mercury", "Explain the symbolism of बुध."],
          ["Jupiter", "Jupiter को भूमिका बताउनुहोस्।"],
          ["unsupported_request", locale === "en" ? "What is the atomic mass of Mercury?" : "बुध वा गुरुको अर्थ बुझाउनुहोस्।"],
          ["insufficient_knowledge", locale === "en" ? "What is Saturn?" : "शुक्र के हो?"],
        ];
        for (const [index, [expected, question]] of questions.entries()) {
          stage = locale + " turn " + (index + 1);
          const result = page.waitForResponse(r => r.request().method() === "POST"
            && r.url().startsWith(api + "/api/v1/chat?"));
          await input.fill(question);
          await input.press("Enter");
          const response = await result;
          assert.equal(response.status(), 200);
          const data = await response.json();
          assert.equal(data.language, locale);
          assert.equal(data.parts.length, 1);
          const [part] = data.parts;
          const reply = page.locator(".chat-turn").nth(index).locator(".chat-reply");
          await reply.waitFor();
          const citation = part.citation;
          const outcome = citation?.citation_id ?? part.reason;
          console.log(stage, outcome);
          const target = { topic: "planet_general", planet: expected };
          if (citation) {
            assert.ok(pins[locale][expected]);
            assert.deepEqual(part.claim.target, target);
            assert.deepEqual(citation.applicability, target);
            assert.equal(citation.tier, 2);
            assert.equal(citation.source_version, 1);
            assert.equal(part.claim.citation_id, outcome);
            assert.deepEqual([citation.chapter, citation.page, citation.verse], ["II", "14", "1"]);
            await reply.locator("details.chat-evidence > summary").click();
            const excerpt = reply.locator(".chat-passage p:last-child");
            await excerpt.waitFor();
            assert.equal(await excerpt.textContent(), part.approved_passage);
            assert.equal(await excerpt.getAttribute("lang"), citation.language);
            const meta = reply.locator("details.chat-evidence dd");
            assert.equal(await meta.locator("code").innerText(), outcome);
            const label = locale === "en" ? "English" : "नेपाली";
            const digest = createHash("sha256").update(part.approved_passage).digest("hex");
            assert.equal(citation.content_sha256, digest);
            records.push(citation.language === locale && digest === pins[locale][expected]
              && await meta.first().innerText() === label
              && outcome === `kundali-jataka-symbolism-${locale}@1/${expected.toLowerCase()}-symbolism@1`);
          } else {
            assert.equal(await reply.locator(".chat-evidence").count(), 0);
            assert.equal(part.disposition, "unavailable");
            await reply.getByText(part.message, { exact: true }).waitFor();
            records.push(outcome === expected);
          }
        }
      } finally { await context.close(); }
      // The application permits ten turns per account per minute.
      if (locale === "en") await new Promise(resolve => setTimeout(resolve, 61000));
    }
    assert.equal(records.filter(Boolean).length, 20);
  } finally { await browser.close(); }
}
run().catch(error => {
  console.error(stage, error.name, String(error.message).split("\n")[0]);
  process.exitCode = 1;
});
