import assert from "node:assert/strict";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";
import { chromium, firefox, webkit } from "playwright";

const origin = new URL(process.env.KUNDALI_LANDING_ORIGIN ?? "http://127.0.0.1:3102").origin;
const screenshots = process.env.KUNDALI_LANDING_SCREENSHOTS;
const evidence = process.env.KUNDALI_LANDING_EVIDENCE;
const require = createRequire(import.meta.url);
const axePath = require.resolve("axe-core/axe.min.js");
const approved = JSON.parse(await readFile(new URL("../../backend/tests/fixtures/multilingual-retrieval-v1.json", import.meta.url), "utf8"));
const copy = {
  en: require("../src/i18n/landing.en.json"),
  ne: require("../src/i18n/landing.ne.json"),
};
const workspace = {
  en: require("../src/i18n/en.json").userWorkspace,
  ne: require("../src/i18n/ne.json").userWorkspace,
};
const widths = [1440, 1280, 820, 768, 390, 320];
const results = { renders: [], interactions: [], routes: [], axe: [], engines: [], errors: [] };

assert.deepEqual(Object.keys(copy.en).sort(), Object.keys(copy.ne).sort());

for (const location of [screenshots, evidence]) {
  if (location) await mkdir(location, { recursive: true });
}

async function session(browser, viewport, reducedMotion = "reduce") {
  const context = await browser.newContext({
    viewport, reducedMotion, serviceWorkers: "block",
  });
  await context.route("**/*", async route => {
    const req = route.request();
    const url = new URL(req.url());
    if (url.origin !== origin || (url.pathname.startsWith("/api/") && url.pathname !== "/api/auth/refresh")) {
      results.errors.push({ unexpectedRequest: req.method() + " " + url.origin + url.pathname });
      return route.abort();
    }
    if (url.pathname === "/api/auth/refresh") return route.fulfill({ json: { authenticated: false } });
    return route.continue();
  });
  const page = await context.newPage();
  page.on("pageerror", error => results.errors.push({ runtime: error.message }));
  page.on("console", message => {
    if (message.type() === "error") results.errors.push({ console: message.text() });
  });
  page.on("response", response => {
    if (response.status() >= 400) results.errors.push({ response: response.status() + " " + response.url() });
  });
  await page.addInitScript(() => {
    window.landingMetrics = { shifts: [], tasks: [] };
    for (const [type, key] of [["layout-shift", "shifts"], ["longtask", "tasks"]]) {
      if (!PerformanceObserver.supportedEntryTypes.includes(type)) continue;
      new PerformanceObserver(list => {
        for (const entry of list.getEntries()) {
          if (!entry.hadRecentInput) window.landingMetrics[key].push(entry.value ?? entry.duration);
        }
      }).observe({ type, buffered: true });
    }
  });
  return { context, page };
}

async function landing(page, locale) {
  await page.goto(origin + (locale === "en" ? "/" : "/?lang=ne"), { waitUntil: "domcontentloaded" });
  await page.waitForFunction(lang => document.documentElement.lang === lang &&
    document.querySelectorAll("#top").length === 1 && document.querySelector("#hero-title"), locale);
  await page.locator(".hero-scenery img:visible").evaluate(img => img.decode());
  await page.evaluate(() => document.fonts.ready);
}

async function render(page, locale, width) {
  const t = copy[locale];
  const height = width > 820 ? 900 : width <= 390 ? 844 : 1024;
  await page.setViewportSize({ width, height });
  await landing(page, locale);
  assert.equal(await page.title(), t.metaTitle);
  assert.equal(await page.getByRole("heading", { level: 1 }).innerText().then(value => value.replace(/\s+/g, " ")), t.h1a + " " + t.h1b);
  assert.equal(await page.locator('meta[name="description"]').getAttribute("content"), t.metaDescription);
  const canonical = await page.locator('link[rel="canonical"]').getAttribute("href");
  assert.equal(new URL(canonical, origin).pathname, "/");
  assert.equal(new URL(canonical, origin).search, locale === "ne" ? "?lang=ne" : "");
  const social = page.locator('meta[property="og:image"]');
  if (await social.count()) {
    assert.equal(new URL(await social.getAttribute("content"), origin).pathname, "/brand/social.jpg");
    assert.equal(await page.locator('meta[property="og:image:width"]').getAttribute("content"), "1200");
  } else if (process.env.KUNDALI_LANDING_EXPECT_SOCIAL === "1") {
    assert.fail("A configured deployment origin must emit the R.3 social card");
  }
  assert.match(await page.locator('link[rel="icon"]').getAttribute("href"), /^\/favicon\.ico/);
  assert.match(await page.locator(".hero-proof").innerText(), /25\.37°/);

  const layout = await page.evaluate(() => {
    const picture = document.querySelector(".hero-scenery img");
    const bounds = element => {
      const { x, y, width, height } = element.getBoundingClientRect();
      return { x, y, width, height };
    };
    const geometry = document.querySelector(".hero-plate");
    const heading = document.querySelector("#hero-title");
    return {
      viewport: innerWidth,
      width: document.documentElement.scrollWidth,
      clipped: [...document.querySelectorAll("#top header a, #top main a")].some(element => {
        const rect = bounds(element);
        return rect.width && (rect.x < -1 || rect.x + rect.width > innerWidth + 1);
      }),
      svg: bounds(geometry),
      headline: bounds(heading),
      font: getComputedStyle(heading).fontFamily,
      accentStyle: getComputedStyle(heading.querySelector("em")).fontStyle,
      chartInk: getComputedStyle(document.querySelector("#chart-title")).color,
      image: new URL(picture.currentSrc).pathname,
      atmosphere: getComputedStyle(picture).animationName,
      images: performance.getEntriesByType("resource")
        .filter(entry => /\.(webp|svg|jpg)(?:$|\?)/.test(entry.name))
        .map(entry => ({ path: new URL(entry.name).pathname, encoded: entry.encodedBodySize, transfer: entry.transferSize })),
      stability: window.landingMetrics,
    };
  });
  assert.ok(layout.width <= width && !layout.clipped, JSON.stringify({ locale, width, layout }));
  assert.equal(layout.accentStyle, "normal");
  assert.equal(layout.chartInk, "rgb(246, 234, 217)");
  assert.ok(layout.svg.width >= (width <= 390 ? width - 45 : 270), JSON.stringify({ locale, width, layout }));
  assert.match(layout.font, locale === "ne" ? /Devanagari/ : /Baskerville Old Face.*Georgia/);
  assert.equal(layout.atmosphere, "none");
  const poster = width <= 680 ? "ringed-world-850.webp" : "ringed-world-1672.webp";
  assert.ok(layout.image.endsWith(poster));
  assert.ok(!layout.images.some(image => image.path.includes("ringed-world") && !image.path.endsWith(poster)));
  results.renders.push({ locale, width, ...layout });

  if (width === 1440 || width === 320) {
    await page.addScriptTag({ path: axePath });
    const violations = await page.evaluate(async () => (await window.axe.run("#top", {
      runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] },
    })).violations.map(item => [item.id, item.nodes.map(node => node.target)]));
    results.axe.push({ locale, width, violations });
    assert.deepEqual(violations, [], JSON.stringify({ locale, width, violations }));
  }

  if (screenshots && [390, 1440].includes(width)) {
    const size = width === 1440 ? "desktop" : "mobile";
    await page.screenshot({ path: path.join(screenshots, "hero-" + size + "-" + locale + ".png") });
    await page.locator(".tradition img").scrollIntoViewIfNeeded();
    await page.locator(".tradition img").evaluate(img => img.decode());
    await page.locator(".atlas-strip img").evaluateAll(imgs => Promise.all(imgs.map(img => img.decode())));
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.screenshot({ path: path.join(screenshots, "landing-" + size + "-" + locale + ".png"), fullPage: true });
  }
}

async function interact(page, locale) {
  const t = copy[locale];
  const atlas = page.locator("#grahas:visible");
  const chart = page.locator("#chart:visible");
  const assistant = page.locator("#assistant:visible");
  const timing = page.locator("#time:visible");
  await page.keyboard.press("Tab");
  assert.equal(await page.evaluate(() => document.activeElement?.getAttribute("href")), "#main");
  await page.keyboard.press("Enter");
  assert.equal(await page.evaluate(() => document.activeElement.id), "main");

  await atlas.locator(".atlas-strip button").nth(7).press("Enter");
  assert.equal(await atlas.locator(".atlas-strip button").nth(7).getAttribute("aria-pressed"), "true");
  assert.match(await atlas.locator(".planet-image-layer img").getAttribute("src"), /rahu-node.svg$/);
  await atlas.locator(".atlas-strip button").nth(8).click();
  assert.match(await atlas.locator(".planet-image-layer img").getAttribute("src"), /ketu-node.svg$/);
  await atlas.getByRole("link", { name: t.atlasLink }).click();
  await page.waitForURL(url => url.hash === "#chart", { waitUntil: "domcontentloaded" });
  assert.equal(await chart.locator(".fact-grid code").innerText(), "f_ketu");
  await chart.getByRole("button", { name: t.formats[1] }).press("Space");
  const south = chart.locator(".chart-field svg");
  assert.ok((await south.getAttribute("aria-label")).endsWith(t.formats[1]));
  const target = south.locator('g[role=button]').filter({ hasText: /Mo|च/ }).first();
  await target.focus();
  assert.ok(await target.evaluate(el => el.matches(":focus-visible")));
  await target.press("Enter");
  await chart.getByText(t.table, { exact: true }).press("Enter");
  assert.equal(await chart.locator("tbody tr").count(), 10);
  await chart.locator("tbody tr").nth(1).getByRole("button").press("Enter");
  assert.equal(await chart.locator(".fact-grid code").innerText(), "f_sun");
  assert.equal(await chart.locator("tbody tr").nth(1).getByRole("button").getAttribute("aria-pressed"), "true");

  await page.locator("#method .pipeline-sequence button").nth(4).click();
  assert.equal(await page.locator("#method .pipeline-explanation h3").innerText(), t.steps[4][0]);
  const originalTime = await timing.locator(".period-output time").first().getAttribute("datetime");
  for (const level of t.levels.slice(1)) {
    await timing.getByRole("button", { name: level, exact: true }).press("Enter");
    assert.equal(await timing.getByRole("button", { name: level, exact: true }).getAttribute("aria-pressed"), "true");
  }
  assert.equal(await timing.getByLabel(t.period).locator("option").count(), 9);
  await timing.getByLabel(t.period).selectOption("0");
  assert.notEqual(await timing.locator(".period-output time").first().getAttribute("datetime"), originalTime);
  const proportional = await timing.locator(".intervals > :is(button, .period-micro)").evaluateAll(elements =>
    elements.reduce((sum, element) => sum + parseFloat(element.style.getPropertyValue("--span")), 0));
  assert.ok(Math.abs(proportional - 100) < 0.01);
  await timing.getByRole("button", { name: t.reset }).click();
  assert.equal(await timing.locator(".period-output time").first().getAttribute("datetime"), originalTime);
  await timing.locator(".transit li button").nth(1).click();
  assert.equal(await timing.locator(".transit li button").nth(1).getAttribute("aria-pressed"), "true");

  await assistant.getByRole("link", { name: new RegExp(t.lookUp) }).click();
  await page.waitForURL(url => url.hash === "#chart-moon", { waitUntil: "domcontentloaded" });
  await page.waitForFunction(() => document.querySelector("#chart .fact-grid code")?.textContent === "f_moon");
  await chart.locator(".chart-names button").first().click();
  assert.equal(await chart.locator(".fact-grid code").innerText(), "f_sun");
  await assistant.getByRole("link", { name: new RegExp(t.lookUp) }).click();
  assert.equal(await chart.locator(".fact-grid code").innerText(), "f_moon");
  await assistant.getByRole("button", { name: t.prompts[1] }).press("Enter");
  await assistant.locator("summary").press("Enter");
  const expected = approved.passages.find(item => item.id === "moon-" + locale && item.state === "approved");
  assert.equal(await assistant.locator("blockquote").innerText(), expected.text);
  assert.equal(await assistant.locator("blockquote").getAttribute("lang"), expected.language);
  assert.equal(await assistant.locator(".citation-metadata code").last().innerText(), expected.id);
  await assistant.getByRole("button", { name: t.prompts[2] }).click();
  await assistant.getByText(t.noEvidence, { exact: true }).waitFor();

  const faq = page.locator("#privacy details").first();
  await faq.locator("summary").press("Enter");
  assert.ok(await faq.evaluate(element => element.open));
  results.interactions.push(locale);
}

async function checkRoutes(page, locale) {
  const t = copy[locale];
  const routes = [
    [page.locator(".hero:visible").getByRole("link", { name: t.create }), "/register", "#auth-panel-heading"],
    [page.locator(".site-header:visible").getByRole("link", { name: t.signIn }), "/login", "#auth-panel-heading"],
    [page.locator("#privacy:visible").getByRole("link", { name: t.privacyLink }), "/privacy", "main"],
    [page.locator(".hero:visible").getByRole("link", { name: t.sampleAction }), "/user", "main"],
  ];
  for (const [link, route, selector] of routes) {
    await landing(page, locale);
    await link.click();
    await page.waitForURL(url => url.pathname === route && (locale === "en" ? !url.search : url.searchParams.get("lang") === "ne"),
      { waitUntil: "domcontentloaded" });
    await page.locator(selector).first().waitFor();
    if (route === "/user") {
      await page.getByRole("button", { name: workspace[locale].syntheticPreviewButton, exact: true }).click();
      await page.getByText(workspace[locale].sampleBannerTitle, { exact: true }).waitFor();
      assert.ok(await page.locator('main svg[role="group"]').first().isVisible());
    }
    results.routes.push({ locale, route });
  }
}

const browser = await chromium.launch();
try {
  for (const locale of ["en", "ne"]) {
    for (const width of widths) {
      const { page, context } = await session(browser, { width, height: 900 });
      try { await render(page, locale, width); } finally { await context.close(); }
    }
    const { page, context } = await session(browser, { width: locale === "en" ? 1280 : 390, height: 900 });
    try {
      await landing(page, locale);
      await interact(page, locale);
      await checkRoutes(page, locale);
    } finally { await context.close(); }
  }
  const { page, context } = await session(browser, { width: 1440, height: 900 }, "no-preference");
  try {
    await landing(page, "en");
    const atmospheric = page.locator(".hero-scenery img");
    assert.match(await atmospheric.evaluate(img => getComputedStyle(img).animationName), /planet-reveal/);
    assert.equal(await atmospheric.evaluate(img => getComputedStyle(img).animationDuration), "4.3s");
    await page.waitForFunction(() => {
      const transform = getComputedStyle(document.querySelector(".hero-scenery img")).transform;
      return transform === "none" || new DOMMatrixReadOnly(transform).isIdentity;
    });
    await page.setViewportSize({ width: 390, height: 844 });
    assert.equal(await atmospheric.evaluate(img => getComputedStyle(img).animationName), "none");
  } finally { await context.close(); }

  if (process.env.KUNDALI_LANDING_ENGINES === "1") {
    for (const engine of [firefox, webkit]) {
      const instance = await engine.launch();
      try {
        const { context, page } = await session(instance, { width: 390, height: 844 });
        try {
          await landing(page, "ne");
          assert.ok(await page.locator(".hero-proof").isVisible());
          // The Playwright WebKit port can report a smaller CSS viewport at OS display scaling.
          const layout = await page.evaluate(() => ({
            viewport: innerWidth,
            documentWidth: document.documentElement.scrollWidth,
            chartWidth: document.querySelector(".hero-plate").getBoundingClientRect().width,
          }));
          assert.ok(layout.documentWidth <= layout.viewport && layout.chartWidth >= 270);
          await page.locator("#chart .chart-controls button").last().click();
          assert.ok((await page.locator("#chart svg[role=group]").getAttribute("aria-label")).endsWith(copy.ne.formats[1]));
          results.engines.push({ name: engine.name(), ...layout });
        } finally { await context.close(); }
      } finally { await instance.close(); }
    }
  }
  assert.deepEqual(results.errors, []);
  console.log("Celestial Heritage passed 12 bilingual renders, responsive assets, keyboard demos, routes, reduced motion and targeted axe scans.");
} finally {
  if (evidence) await writeFile(path.join(evidence, "browser-verification.json"), JSON.stringify(results, null, 2));
  await browser.close();
}
