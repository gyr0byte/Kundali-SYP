import { chromium } from "playwright";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const web = "http://127.0.0.1:3196", api = "http://127.0.0.1:8421";
const password = readFileSync(0, "utf8").trim();
assert.ok(password);
const records = [];
let stage = "Chromium startup";
async function run() {
  const browser = await chromium.launch({ args: ["--no-proxy-server"] });
  try {
    for (const locale of ["en", "ne"]) {
      stage = locale + " synthetic account login";
      const context = await browser.newContext({ reducedMotion: "reduce" });
      try {
        await context.route("**/*", route =>
          [web, api].includes(new URL(route.request().url()).origin) ? route.continue() : route.abort()
        );
        const page = await context.newPage();
        const route = "/user/assistant";
        await page.goto(web + "/login?redirect=" + encodeURIComponent(route), { timeout: 90000 });
        await page.locator("#login-email").fill("tier1-demo-user@example.com");
        await page.locator("#login-password").fill(password);
        const login = page.waitForResponse(r => r.url() === web + "/api/auth/login", { timeout: 80000 });
        await page.locator('form button[type="submit"]').click();
        assert.equal((await login).status(), 200);
        await page.waitForURL(url => url.pathname === route, { timeout: 95000 });
        await page.goto(web + route + "?lang=" + locale, { timeout: 95000 });
        const input = page.locator("#chat-question");
        await input.waitFor({ timeout: 55000 });
        await page.waitForFunction(lang => document.documentElement.lang === lang, locale, { timeout: 20000 });
        const questions = locale === "en" ? [
          ["public-explanation", "Could someone unpack the significance of Rahu?"],
          ["prepared-concept", "What is Venus?"],
          ["ambiguous", "Could someone unpack the meaning of Rahu or Ketu?"]
        ] : [
          ["public-explanation", "राहुको प्रतीकात्मक अर्थ सजिलो भाषामा बुझाउनुहोस्।"],
          ["prepared-concept", "शुक्र के हो?"],
          ["ambiguous", "राहु वा केतुको अर्थ बुझाउनुहोस्।"]
        ];
        const turns = page.locator(".chat-turn");
        for (const [index, [kind, question]] of questions.entries()) {
          stage = locale + " " + kind;
          const result = page.waitForResponse(r => r.request().method() === "POST"
            && r.url().startsWith(api + "/api/v1/chat?"), { timeout: 45000 });
          await input.fill(question);
          await input.press("Enter");
          const response = await result;
          assert.equal(response.status(), 200);
          const data = await response.json();
          assert.equal(data.language, locale);
          const [part] = data.parts;
          assert.equal(data.parts.length, 1);
          assert.equal(part.snapshot ?? null, null);
          const reply = turns.nth(index).locator(".chat-reply");
          await reply.waitFor();
          assert.equal(await reply.getAttribute("lang"), locale);
          if (kind === "prepared-concept") {
            assert.equal(part.disposition, "supported");
            assert.equal(part.citation.tier, 1);
            assert.equal(part.citation.language, "en");
            assert.ok(part.citation?.citation_id);
            assert.equal(part.claim.citation_id, part.citation.citation_id);
            assert.ok(part.approved_passage?.trim());
            const excerpt = reply.locator(".chat-passage p:last-child");
            const summary = reply.locator("details.chat-evidence > summary");
            await excerpt.waitFor({ state: "attached" });
            assert.equal(await excerpt.isVisible(), true);
            assert.equal(await reply.locator("details.chat-evidence[open]").count(), 0);
            await summary.click();
            await excerpt.waitFor();
            assert.equal(await excerpt.textContent(), part.approved_passage);
            assert.equal(await excerpt.getAttribute("lang"), part.citation.language);
            const meta = reply.locator("details.chat-evidence dd");
            assert.equal(await meta.first().innerText(), locale === "en" ? "English" : "अङ्ग्रेजी");
            assert.equal(await meta.locator("code").innerText(), part.citation.citation_id);
            await summary.click();
            await excerpt.waitFor({ state: "hidden" });
          } else {
            assert.equal(part.reason, kind === "ambiguous" ? "unsupported_request" : "insufficient_knowledge");
            assert.equal(part.citation ?? null, null);
            assert.equal(await reply.locator(".chat-evidence").count(), 0);
            assert.ok(part.message);
            await reply.getByText(part.message, { exact: true }).waitFor();
          }
          records.push({ locale, kind, response: data.outcome, reason: part.reason ?? null,
            citation_id: part.citation?.citation_id ?? null, source_language: part.citation?.language ?? null });
        }
        assert.deepEqual(await turns.locator(".chat-question p").allTextContents(), questions.map(q => q[1]));
        await page.locator(".chat-thread-heading button").click();
        await turns.first().waitFor({ state: "detached" });
      } finally { await context.close(); }
    }
  } finally { await browser.close(); }
}
run().then(() => console.log(JSON.stringify(records))).catch(error => {
  console.error(stage, error.name, String(error.message).split("\n")[0]);
  process.exitCode = 1;
});
