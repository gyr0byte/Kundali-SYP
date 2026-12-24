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
const results = { renders: [], interactions: [], routes: [], axe: [], engines: [], playback: [], fontSwap: [], errors: [] };

assert.deepEqual(Object.keys(copy.en).sort(), Object.keys(copy.ne).sort());

for (const location of [screenshots, evidence]) {
  if (location) await mkdir(location, { recursive: true });
}

async function session(browser, viewport, reducedMotion = "reduce", recordVideo) {
  const context = await browser.newContext({
    viewport, reducedMotion, serviceWorkers: "block", recordVideo,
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
  await page.locator(".hero-scene img").evaluateAll(imgs => Promise.all(imgs.map(img => img.decode())));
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
  assert.equal(await page.locator(".hero-art-credit").innerText(), t.visual);
  assert.equal(await page.locator(".hero video").getAttribute("src"), null);

  const layout = await page.evaluate(() => {
    const bounds = element => {
      const { x, y, width, height } = element.getBoundingClientRect();
      return { x, y, width, height };
    };
    const heading = document.querySelector("#hero-title");
    const layers = [...document.querySelectorAll(".hero-scene img")];
    const hero = document.querySelector(".hero");
    const actions = document.querySelector(".hero .hero-actions");
    const scene = document.querySelector(".hero-illustration");
    return {
      viewport: innerWidth,
      width: document.documentElement.scrollWidth,
      clipped: [...document.querySelectorAll("#top header a, #top main a")].some(element => {
        const rect = bounds(element);
        return rect.width && (rect.x < -1 || rect.x + rect.width > innerWidth + 1);
      }),
      artwork: layers.map(image => ({ ...bounds(image), path: new URL(image.currentSrc).pathname,
        animation: getComputedStyle(image.parentElement).animationName })),
      hero: bounds(hero),
      scene: bounds(scene),
      actions: bounds(actions),
      headline: bounds(heading),
      font: getComputedStyle(heading).fontFamily,
      heroInk: getComputedStyle(heading).color,
      chartInk: getComputedStyle(document.querySelector("#chart-title")).color,
      images: performance.getEntriesByType("resource")
        .filter(entry => /\.(webp|svg|jpg)(?:$|\?)/.test(entry.name))
        .map(entry => ({ path: new URL(entry.name).pathname, encoded: entry.encodedBodySize, transfer: entry.transferSize })),
      stability: window.landingMetrics,
    };
  });
  assert.ok(layout.width <= width && !layout.clipped, JSON.stringify({ locale, width, layout }));
  assert.equal(layout.heroInk, "rgb(80, 38, 37)");
  assert.equal(layout.chartInk, "rgb(246, 234, 217)");
  assert.match(layout.font, locale === "ne" ? /Devanagari/ : /Baskerville Old Face.*Georgia/);
  const previews = page.locator(".tour figure img");
  assert.equal(await previews.count(), Object.keys(t.tour.alt).length);
  assert.deepEqual(await previews.evaluateAll(images => images.map(image => [
    image.alt, image.loading, image.closest("a").href === image.src,
  ])), ["chart", "milan", "calendar", "marketplace", "nepali"].map(name =>
    [t.tour.alt[name], "lazy", true]));
  assert.equal(await page.locator("#membership dt").count(), 3);
  assert.equal(await page.locator("#membership :is(a, button)").count(), 0);
  assert.deepEqual(await page.locator('#top a[href^="#"]').evaluateAll(links =>
    links.map(link => link.hash).filter(hash => !document.getElementById(hash.slice(1)))), []);

  const expected = width <= 680 ? ["saturn-static-648.webp", "sage-600.webp"] : ["saturn-static.webp", "sage-1056.webp"];
  assert.deepEqual(layout.artwork.map(layer => layer.path.split("/").at(-1)), expected);
  assert.ok(layout.artwork.every(layer => layer.animation === "none" && layer.width > 0 && layer.height > 0));
  assert.deepEqual(layout.images.filter(image => /\/(?:saturn-static|sage-)/.test(image.path))
    .map(image => image.path.split("/").at(-1)).sort(), expected.sort());
  if (width <= 900) {
    assert.ok(layout.actions.y + layout.actions.height <= layout.scene.y && layout.actions.y + layout.actions.height < height);
  }
  results.renders.push({ locale, width, ...layout });

  if (width === 1440 || width === 320) {
    await page.addScriptTag({ path: axePath });
    const violations = await page.evaluate(async () => (await window.axe.run("#top", {
      runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] },
    })).violations.map(item => [item.id, item.nodes.map(node => node.target)]));
    results.axe.push({ locale, width, violations });
    assert.deepEqual(violations, [], JSON.stringify({ locale, width, violations }));
  }

  if (screenshots && [320, 390, 1440].includes(width)) {
    const size = width === 1440 ? "desktop" : width === 390 ? "mobile" : "320";
    await page.screenshot({ path: path.join(screenshots, "hero-" + size + "-" + locale + ".png") });
    if (width === 1440) {
      await page.locator(".tradition img").scrollIntoViewIfNeeded();
      await page.locator(".tradition img").evaluate(img => img.decode());
      await page.locator(".atlas-strip img").evaluateAll(imgs => Promise.all(imgs.map(img => img.decode())));
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.screenshot({ path: path.join(screenshots, "landing-" + size + "-" + locale + ".png"), fullPage: true });
    }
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

  const breakdown = page.locator("#milan details");
  await breakdown.locator("summary").press("Enter");
  assert.equal(await breakdown.locator("li:visible").count(), 8);
  await breakdown.locator("summary").press("Space");
  assert.ok(await breakdown.locator("summary").evaluate(el => document.activeElement === el));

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
    [page.locator(".hero:visible").getByRole("link", { name: t.heroSampleAction }), "/user", "main"],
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
  await landing(page, locale);
  const alternate = locale === "en" ? "ne" : "en";
  const target = page.locator(`.site-header .languages a[lang="${alternate}"]`);
  await target.click();
  await page.waitForFunction(lang => document.documentElement.lang === lang, alternate);
  assert.equal(await target.getAttribute("aria-current"), "page");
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
    const video = page.locator(".hero video");
    const control = page.locator(".hero-motion-control");
    const intro = page.locator("#birth-sky");
    const introTop = await intro.evaluate(section => section.offsetTop);
    await page.getByRole("button", { name: copy.en.saturnMotion.pause, exact: true }).waitFor();
    const geometry = await page.locator(".hero-saturn-media").boundingBox();
    const observed = await video.evaluate(el => ({
      width: el.videoWidth, height: el.videoHeight, duration: el.duration,
      muted: el.muted, playsInline: el.playsInline, loops: el.loop,
    }));
    assert.deepEqual(observed, { width: 1328, height: 586, duration: 7, muted: true, playsInline: true, loops: true });
    assert.equal(await video.evaluate(el => getComputedStyle(el).visibility), "visible");
    await control.press("Space");
    await page.getByRole("button", { name: copy.en.saturnMotion.play, exact: true }).waitFor();
    assert.ok(await video.evaluate(el => el.paused));
    await page.locator("#method").scrollIntoViewIfNeeded();
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
    assert.ok(await video.evaluate(el => el.paused));
    await control.press("Enter");
    await page.getByRole("button", { name: copy.en.saturnMotion.pause, exact: true }).waitFor();
    await page.locator("#method").scrollIntoViewIfNeeded();
    await page.waitForFunction(() => document.querySelector(".hero video").paused);
    const atRest = await video.evaluate(el => el.currentTime);
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
    await page.waitForFunction(time => document.querySelector(".hero video").currentTime > time, atRest);
    const boundaries = await video.evaluate(el => new Promise(resolve => {
      let previous;
      const wraps = [];
      const frame = (_, metadata) => {
        const current = metadata.mediaTime;
        if (previous !== undefined && current < previous - el.duration / 2) wraps.push({ last: previous, first: current });
        previous = current;
        if (wraps.length === 3) resolve(wraps);
        else el.requestVideoFrameCallback(frame);
      };
      el.requestVideoFrameCallback(frame);
    }));
    assert.ok(boundaries.every(({ last, first }) => last >= 6.8 && first <= .2), JSON.stringify(boundaries));
    assert.deepEqual(await page.locator(".hero-saturn-media").boundingBox(), geometry);
    assert.equal(await intro.evaluate(section => section.offsetTop), introTop);
    await page.evaluate(() => {
      Object.defineProperty(document, "visibilityState", { configurable: true, value: "hidden" });
      document.dispatchEvent(new Event("visibilitychange"));
    });
    await page.waitForFunction(() => document.querySelector(".hero video").paused);
    await page.evaluate(() => {
      Reflect.deleteProperty(document, "visibilityState");
      document.dispatchEvent(new Event("visibilitychange"));
    });
    await page.waitForFunction(() => !document.querySelector(".hero video").paused);
    await page.emulateMedia({ reducedMotion: "reduce" });
    await control.waitFor({ state: "hidden" });
    assert.ok(await video.evaluate(el => el.paused));
    assert.equal(await video.evaluate(el => getComputedStyle(el).visibility), "hidden");
    results.playback.push({ browser: "chromium", ...observed, alpha: true, boundaries, pausedOffscreen: true, pausedInHiddenTab: true, noLayoutShift: true });
  } finally { await context.close(); }

  for (const locale of ["en", "ne"]) {
    const recordVideo = locale === "en" && process.env.KUNDALI_LANDING_RECORD_MOTION === "1" && screenshots
      ? { dir: evidence ?? screenshots, size: { width: 960, height: 600 } } : undefined;
    const { page, context } = await session(browser, { width: 1440, height: 900 }, "no-preference", recordVideo);
    try {
      await landing(page, locale);
      await page.waitForFunction(() => document.querySelector(".hero video").currentTime >= 1.6);
      if (screenshots) await page.screenshot({ path: path.join(screenshots, "hero-animated-desktop-" + locale + ".png") });
      if (recordVideo) await page.waitForTimeout(6500);
    } finally {
      await context.close();
      if (recordVideo) await page.video().saveAs(path.join(screenshots, "hero-motion-en.webm"));
    }
  }

  const { page: mobile, context: mobileContext } = await session(browser, { width: 390, height: 844 }, "no-preference");
  try {
    await landing(mobile, "en");
    assert.equal(await mobile.locator(".hero video").getAttribute("src"), null);
    assert.equal(await mobile.locator(".hero-motion-control").count(), 0);
  } finally { await mobileContext.close(); }

  const { page: opaque, context: opaqueContext } = await session(browser, { width: 1440, height: 900 }, "no-preference");
  try {
    await opaque.addInitScript(() => {
      const original = CanvasRenderingContext2D.prototype.getImageData;
      CanvasRenderingContext2D.prototype.getImageData = function (...args) {
        const pixels = original.apply(this, args);
        if (this.canvas.width === 64 && this.canvas.height === 28) pixels.data[3] = 255;
        return pixels;
      };
    });
    const attempted = opaque.waitForRequest(request => request.url().endsWith("/saturn-transparent.webm"));
    await landing(opaque, "en");
    await attempted;
    await opaque.waitForFunction(() => !document.querySelector(".hero video").hasAttribute("src"));
    assert.equal(await opaque.locator(".hero video").evaluate(el => getComputedStyle(el).visibility), "hidden");
    assert.equal(await opaque.locator(".hero-motion-control").count(), 0);
  } finally { await opaqueContext.close(); }

  for (const width of [390, 320]) {
    const { page, context } = await session(browser, { width, height: 844 });
    let releaseFont;
    const hold = new Promise(resolve => { releaseFont = resolve; });
    try {
      await page.route("**/fonts/noto-sans-devanagari-devanagari.woff2", async route => {
        await hold;
        await route.continue();
      });
      await page.goto(origin + "/?lang=ne", { waitUntil: "domcontentloaded" });
      const scene = page.locator(".hero-illustration");
      await scene.waitFor();
      const fallback = (await scene.boundingBox()).y;
      releaseFont();
      await page.evaluate(() => document.fonts.ready);
      const loaded = (await scene.boundingBox()).y;
      results.fontSwap.push({ width, fallback, loaded });
      assert.ok(Math.abs(fallback - loaded) <= 1, JSON.stringify({ width, fallback, loaded }));
    } finally {
      releaseFont();
      await context.close();
    }
  }

  if (process.env.KUNDALI_LANDING_ENGINES === "1") {
    for (const engine of [firefox, webkit]) {
      const instance = await engine.launch();
      try {
        const { context, page } = await session(instance, { width: 390, height: 844 });
        try {
          await landing(page, "ne");
          assert.ok(await page.locator(".hero-sage img").isVisible());
          // The Playwright WebKit port can report a smaller CSS viewport at OS display scaling.
          const layout = await page.evaluate(() => ({
            viewport: innerWidth,
            documentWidth: document.documentElement.scrollWidth,
            artWidth: document.querySelector(".hero-sage").getBoundingClientRect().width,
          }));
          assert.ok(layout.documentWidth <= layout.viewport && layout.artWidth >= 220);
          await page.locator("#chart .chart-controls button").last().click();
          assert.ok((await page.locator("#chart svg[role=group]").getAttribute("aria-label")).endsWith(copy.ne.formats[1]));
          results.engines.push({ name: engine.name(), ...layout });
        } finally { await context.close(); }
        const desktop = await session(instance, { width: 1440, height: 900 }, "no-preference");
        try {
          await landing(desktop.page, "en");
          const video = desktop.page.locator(".hero video");
          const codec = await video.evaluate(el => el.canPlayType('video/webm; codecs="vp9"'));
          if (codec) {
            await desktop.page.waitForFunction(() => document.querySelector(".hero video").hasAttribute("src"));
            await desktop.page.waitForFunction(() => {
              const el = document.querySelector(".hero video");
              return el.readyState >= 2 || !el.hasAttribute("src");
            }, null, { timeout: 7000 }).catch(error => { if (error.name !== "TimeoutError") throw error; });
          }
          const playback = await video.evaluate(el => {
            if (el.readyState < 2 || el.error) return { alpha: false, presented: "static poster" };
            const canvas = document.createElement("canvas");
            canvas.width = 64;
            canvas.height = 28;
            const ctx = canvas.getContext("2d");
            ctx.drawImage(el, 0, 0, 64, 28);
            const samples = [[1, 1], [62, 1], [32, 14]].map(([x, y]) => ctx.getImageData(x, y, 1, 1).data[3]);
            const alpha = samples[0] < 16 && samples[1] < 16 && samples[2] > 200;
            return { alpha, samples, presented: alpha ? "transparent video" : "static poster" };
          });
          if (playback.alpha) await desktop.page.locator('.hero-planet[data-animated="true"]').waitFor();
          else {
            assert.equal(await video.evaluate(el => getComputedStyle(el).visibility), "hidden");
            assert.ok(await desktop.page.locator(".hero-planet-image").isVisible());
          }
          results.playback.push({ browser: engine.name(), codec, ...playback });
        } finally { await desktop.context.close(); }
      } finally { await instance.close(); }
    }
  }
  assert.deepEqual(results.errors, []);
  console.log("Celestial Heritage passed 12 bilingual renders, responsive assets, keyboard demos, routes, reduced motion and targeted axe scans.");
} finally {
  if (evidence) await writeFile(path.join(evidence, "browser-verification.json"), JSON.stringify(results, null, 2));
  await browser.close();
}
