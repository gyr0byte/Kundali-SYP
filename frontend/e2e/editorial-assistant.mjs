import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { setTimeout as pause } from "node:timers/promises";
import { chromium } from "playwright";

const web = "http://127.0.0.1:3198", api = "http://127.0.0.1:8423";
const password = readFileSync(0, "utf8").trim();
assert.ok(password);
const json = path => JSON.parse(readFileSync(new URL(path, import.meta.url), "utf8"));
const pins = json("./editorial-citations.json");
// Pair numbers follow the approved packet. Each column is a different input style.
const concepts = [
  ["Rahu", "राहु", "Rahu"], ["Ketu", "केतु", "Ketu"],
  ["Mercury", "बुध", "Budh"], ["Jupiter", "बृहस्पति", "Brihaspati"],
  ["Venus", "शुक्र", "Shukra"], ["first house", "पहिलो भाव", "pahilo bhav"],
  ["fourth house", "चौथो भाव", "chautho bhav"], ["seventh house", "सातौँ भाव", "satau bhav"],
  ["tenth house", "दशौँ भाव", "dasau bhav"], ["twelfth house", "बाह्रौँ भाव", "bahrau bhav"],
  ["Aries", "मेष राशि", "Mesh rashi"], ["Taurus", "वृषभ राशि", "Vrishabh rashi"],
  ["Libra", "तुला राशि", "Tula rashi"], ["Aquarius", "कुम्भ राशि", "Kumbha rashi"],
];
const questions = concepts.map(([en, ne, roman], i) => [
  i < 2 ? `What is ${en}?` : `What does ${en} represent?`,
  `${ne} के हो?`, `${roman} ko artha ke ho?`, `${en} को अर्थ के हो?`,
]);
questions.push(
  ["What does my Moon in Ashwini mean?", "मेरो चन्द्र अश्विनीको अर्थ के हो?", "Mero Chandra Ashwini ko artha ke ho?", "मेरो Moon Ashwini को अर्थ के हो?"],
  ["What does my Moon in Ashwini pada 1 mean?", "मेरो चन्द्र अश्विनी पहिलो चरणको अर्थ के हो?", "Mero Chandra Ashwini pahilo pada ko artha ke ho?", "मेरो Moon Ashwini pada 1 को अर्थ के हो?"],
  ["What does my current Ketu Mahadasha mean?", "मेरो हाल केतु महादशाको अर्थ के हो?", "Mero ahile Ketu mahadasha ko artha ke ho?", "मेरो current Ketu महादशा को अर्थ के हो?"],
);

async function chartContext(page, locale) {
  const labels = json(`../src/i18n/${locale}.json`);
  await page.goto(web + "/user?lang=" + locale);
  await page.locator("#active-profile-select").selectOption({ label: "Synthetic Ashwini 01" });
  const calculation = page.waitForResponse(r => r.request().method() === "POST" && r.url().endsWith("/chart"));
  await page.getByRole("button", { name: labels.userWorkspace.calculateChart, exact: true }).click();
  const response = await calculation;
  assert.equal(response.status(), 200);
  const snapshot = response.headers().location.split("/").at(-1);
  const { chart } = await response.json();
  const moon = chart.facts.find(f => f.planet === "Moon");
  assert.equal(moon.nakshatra, "Ashwini");
  assert.equal(moon.pada, 1);
  await page.locator("main").getByRole("link", { name: labels.groundedChat.title, exact: true }).click();
  const picker = page.locator("#chat-chart");
  assert.equal(await picker.inputValue(), snapshot);
  return { picker, snapshot, moon };
}

async function checkPart(part, view, pair, locale, chart) {
  const [id, digest, target, chapter, page, verse] = pins[pair + "-" + locale];
  const { citation, claim, reviewable_claim: review } = part;
  assert.equal(part.disposition, "supported", pair + " " + part.reason);
  assert.deepEqual(claim.target, target);
  assert.deepEqual(citation.applicability, target);
  assert.equal(citation.tier, id.includes("lessons") ? 3 : 2);
  assert.equal(citation.source_version, 1);
  assert.equal(citation.language, locale);
  assert.equal(claim.citation_id, id);
  assert.equal(citation.citation_id, id);
  assert.deepEqual([citation.chapter, citation.page, citation.verse], [chapter, page, verse]);
  assert.equal(citation.content_sha256, digest);
  assert.equal(createHash("sha256").update(part.approved_passage).digest("hex"), digest);
  if (pair >= 15) {
    assert.equal(part.snapshot.snapshot_id, chart.snapshot);
    assert.deepEqual(review.basis.target, target);
    if (pair === 17) {
      assert.equal(review.basis.kind, "dasha_fact");
      assert.ok(review.basis.period_id && part.evaluated_at);
    } else {
      assert.equal(review.basis.fact_id, chart.moon.id);
    }
  } else assert.equal(part.snapshot, null);
  await view.locator("details.chat-evidence > summary").click();
  const excerpt = view.locator(".chat-passage p:last-child");
  await excerpt.waitFor();
  assert.equal(await excerpt.textContent(), part.approved_passage);
  assert.equal(await excerpt.getAttribute("lang"), locale);
  const meta = view.locator("details.chat-evidence dd");
  assert.equal(await meta.locator("code").innerText(), id);
  assert.equal(await meta.first().innerText(), locale === "en" ? "English" : "नेपाली");
}

let stage = "launch", turns = 0, answers = 0;
async function checkLocale(context, locale) {
  const page = await context.newPage();
  page.setDefaultTimeout(80000);
  const route = "/user/assistant";
  await page.goto(web + "/login?redirect=" + encodeURIComponent(route));
  await page.locator("#login-email").fill("editorial-reader@example.com");
  await page.locator("#login-password").fill(password);
  const login = page.waitForResponse(r => r.url() === web + "/api/auth/login");
  await page.locator('form button[type="submit"]').click();
  assert.equal((await login).status(), 200);
  await page.waitForURL(url => url.pathname === route);
  stage = locale + " chart";
  const chart = await chartContext(page, locale);
  const input = page.locator("#chat-question");
  let index = 0;
  async function ask(question, personal) {
    if (turns && turns % 10 === 0) await pause(61000);
    const result = page.waitForResponse(r => r.request().method() === "POST"
      && r.url().startsWith(api + "/api/v1/chat?"));
    await input.fill(question);
    await input.press("Enter");
    const response = await result;
    turns++;
    assert.equal(response.status(), 200);
    assert.equal(response.request().postDataJSON().snapshot_id, personal ? chart.snapshot : undefined);
    const data = await response.json();
    assert.equal(data.language, locale);
    const reply = page.locator(".chat-turn").nth(index++).locator(".chat-reply");
    await reply.waitFor();
    return { data, reply };
  }
  for (const pairs of [[15,16,17], [1,2,3], [4,5,6], [7,8,9], [10,11,12], [13,14]]) {
    const personal = pairs[0] === 15;
    if (!personal) await chart.picker.selectOption("");
    for (const style of [0,1,2,3]) {
      stage = locale + " pairs " + pairs + " style " + style;
      const { data, reply } = await ask(pairs.map(p => questions[p-1][style]).join(" "), personal);
      console.log(stage, data.parts.map(p => p.reason ?? p.citation?.language).join(","));
      assert.equal(data.parts.length, pairs.length);
      for (const [n, pair] of pairs.entries()) {
        await checkPart(data.parts[n], reply.locator(".chat-answer-part").nth(n), pair, locale, chart);
        answers++;
      }
    }
    if (personal) {
      stage = locale + " wrong context";
      const { data, reply } = await ask("What does my Moon in Rohini mean? What does my current Venus Mahadasha mean?", true);
      assert.equal(data.parts.length, 2);
      assert.ok(data.parts.every(p => p.disposition === "unavailable"));
      assert.equal(await reply.locator(".chat-evidence").count(), 0);
    }
  }
  for (const q of [
    "What is Mercury or Jupiter? What is the atomic mass of Mercury? What is Saturn?",
    "Will I be rich during Ketu Mahadasha? Is my Moon strong in Ashwini? What does my Moon in Ashwini mean?",
  ]) {
    stage = locale + " controls " + q;
    const { data, reply } = await ask(q, false);
    console.log(stage, data.parts.map(p => p.reason), data.fallback_code);
    assert.equal(await reply.locator(".chat-evidence").count(), 0);
    assert.ok(data.parts.every(p => p.disposition === "unavailable"));
    if (q.includes("Saturn")) assert.equal(data.parts[2].reason, "insufficient_knowledge");
  }
}

async function run() {
  const browser = await chromium.launch({ args: ["--no-proxy-server"] });
  try {
    for (const locale of ["en", "ne"]) {
      const context = await browser.newContext({ reducedMotion: "reduce" });
      try {
        await context.route("**/*", route =>
          [web, api].includes(new URL(route.request().url()).origin) ? route.continue() : route.abort()
        );
        await checkLocale(context, locale);
      } finally { await context.close(); }
    }
    assert.equal(answers, 136);
  } finally { await browser.close(); }
}
run().catch(error => {
  console.error(stage, error.name, String(error.message).split("\n")[0]);
  process.exitCode = 1;
});
