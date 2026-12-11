import assert from "node:assert/strict";
import { test } from "node:test";
import { chromium } from "playwright";
import { mintSession } from "./acceptance-fixtures.mjs";

const origin = process.env.KUNDALI_HOSTED_ASSISTANT_TEST_ORIGIN;
const localApi = "http://127.0.0.1:8000";
const cors = {
  "access-control-allow-origin": origin,
  "access-control-allow-headers": "Authorization, Content-Type",
};
const account = (role, language) => ({
  id: `synthetic-${role}`, role, language, is_active: true,
  email: `synthetic-${role}@example.test`, created_at: "2026-12-10T00:00:00Z",
});
const saturn = { id: "saturn-english", question: "What does Saturn mean?", locale: "en", style: "en" };
const venus = { id: "venus-nepali", question: "परम्परागत ज्योतिषमा शुक्रको प्रतीकात्मक भूमिका सरल भाषामा खोलिदिनुहोस्।",
  locale: "ne", style: "ne" };

async function mockSession(page, actor, respond) {
  await page.route(/^https?:/, (route) => new URL(route.request().url()).origin === origin
    ? route.continue() : route.abort("blockedbyclient"));
  await page.route("**/api/auth/refresh", (route) => route.fulfill({ json: mintSession(actor) }));
  await page.route(`${localApi}/api/v1/**`, (route) => {
    const request = route.request();
    if (request.method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
    const path = new URL(request.url()).pathname;
    assert.ok(request.headers().authorization?.startsWith("Bearer "));
    return respond(route, path, request);
  });
}

test("local hosted sample and Admin status are bilingual and isolated from chat", {
  skip: !origin, timeout: 100_000,
}, async () => {
  const browser = await chromium.launch();
  try {
    for (const language of ["en", "ne"]) {
      const isNepali = language === "ne";
      const userPage = await browser.newPage({ viewport: { width: isNepali ? 320 : 1280, height: 920 } });
      const adminPage = await browser.newPage();
      try {
        const asked = [];
        const mode = isNepali ? "model_assisted" : "fallback";
        const baseline = { passage: null, citation_id: null, abstention: "Synthetic deterministic abstention." };
        const answer = isNepali
          ? { passage: "यस कृत्रिम शब्दावलीमा शुक्रले सौन्दर्यप्रतिको रुचि र कलामा देखिने मेलको प्रतीक जनाउँछ।",
            citation_id: "synthetic-hosted-assistant@1/venus-nepali-1@1", abstention: null }
          : { passage: "This synthetic glossary calls Saturn the slow-moving teacher.",
            citation_id: "synthetic-hosted-assistant@1/saturn-english-1@1", abstention: null };
        await mockSession(userPage, account("user", language), (route, path, request) => {
          if (path === "/api/v1/assistant-academic/cases") return route.fulfill({ headers: cors, json: [saturn, venus] });
          if (path === "/api/v1/assistant-academic/run") {
            assert.equal(request.method(), "POST");
            asked.push(request.postDataJSON());
            return route.fulfill({ headers: cors, json: { mode, baseline, answer } });
          }
          assert.ok(!/\/chat$|\/conversations(?:\/|$)/.test(path));
          return route.fulfill({ headers: cors, json: { items: [], total: 0, limit: 50, offset: 0 } });
        });
        await userPage.goto(`${origin}/user/assistant?lang=${language}`, { waitUntil: "commit", timeout: 45_000 });
        await userPage.getByText(isNepali ? "होस्टेड मोडेलको शैक्षिक प्रदर्शन" : "Hosted model academic demo", {
          exact: true,
        }).press("Enter");
        const selector = userPage.getByLabel(isNepali ? "नमुना प्रश्न" : "Sample question");
        const selected = isNepali ? venus.id : saturn.id;
        await selector.selectOption(selected);
        await userPage.getByRole("button", { name: isNepali ? "नमुना चलाउनुहोस्" : "Run sample" }).press("Enter");
        await userPage.getByRole("heading", {
          name: isNepali ? "मोडेलको सहायताले तयार उत्तर" : "Deterministic fallback",
        }).waitFor();
        await userPage.getByText(answer.citation_id, { exact: true }).waitFor();
        assert.deepEqual(asked, [{ case_id: selected }]);
        const [width, contentWidth] = await userPage.evaluate(() => [innerWidth, document.documentElement.scrollWidth]);
        assert.ok(contentWidth <= width, `${language} view width ${contentWidth} exceeds viewport width ${width}`);

        await mockSession(adminPage, account("admin", language), (route, path) => {
          if (path === "/api/v1/admin/assistant-academic") {
            return route.fulfill({ headers: cors, json: {
              models: [{ provider: "groq", model: "openai/gpt-oss-20b", status: "ready" }],
              process_dispatches: 8, approved_budget_remaining: 4, outcomes: { accepted: 7 },
            } });
          }
          return route.fulfill({ headers: cors, json: { status: "missing", report: null, stale_reasons: [] } });
        });
        await adminPage.goto(`${origin}/admin`, { waitUntil: "commit", timeout: 45_000 });
        await adminPage.getByRole("button", { name: "AI quality", exact: true }).waitFor();
        if (isNepali) await adminPage.getByRole("button", { name: "नेपाली", exact: true }).click();
        const tab = adminPage.getByRole("button", { name: isNepali ? "एआईको गुणस्तर" : "AI quality", exact: true });
        await tab.press("Enter");
        await adminPage.getByRole("heading", {
          name: isNepali ? "होस्टेड सहायकको प्रदर्शन अवस्था" : "Hosted Assistant demo status",
        }).waitFor();
        await adminPage.getByText("openai/gpt-oss-20b", { exact: true }).waitFor();
      } finally {
        await userPage.close();
        await adminPage.close();
      }
    }
  } finally {
    await browser.close();
  }
});
