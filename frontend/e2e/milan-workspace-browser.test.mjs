import assert from "node:assert/strict";
import { mkdtemp, readFile, rmdir, unlink, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { chromium, webkit } from "playwright";

const require = createRequire(import.meta.url);
const { webpack } = require("next/dist/compiled/webpack/webpack");
const root = fileURLToPath(new URL("../", import.meta.url));
const src = join(root, "src");
const copy = (locale) => require(join(src, "i18n", `milan.${locale}.json`));
const engine = process.env.KUNDALI_MILAN_ENGINE ?? "chromium";

const fixture = `
const React = require("react");
const { createRoot } = require("react-dom/client");
const { MilanWorkspace } = require("@/components/user/MilanWorkspace");
const mount = createRoot(document.getElementById("fixture"));
const profiles = [{ id: "a", label: "Fixture A" }, { id: "b", label: "Fixture B" }];
const items = profiles.flatMap(({ id }) => [true, false].map((current) => ({
  profile_id: id, snapshot_id: id + (current ? "-current" : "-old"),
  profile_revision: current ? 2 : 1, schema_version: id === "b" ? 2 : 1,
  is_current_profile_revision: current, created_at: "2026-01-01T05:00:00Z",
  metadata: { time_certainty: id === "b" ? "unknown" : "approximate", ayanamsha: "lahiri", engine: id === "b" ? "moon-civil-window-v1" : "0.2.1", ephemeris_source: "swieph" },
})));
window.renderMilan = (sessionKey, locale) => mount.render(React.createElement(MilanWorkspace, {
  sessionKey, locale, profiles: sessionKey === "A" ? profiles : [], snapshots: sessionKey === "A" ? items : [],
  compare: (roles, signal) => new Promise((complete) => {
    window.comparisons = (window.comparisons ?? 0) + 1;
    window.comparisonSignal = signal;
    window.fixtureRoles = roles;
    window.completeMilan = (unavailable) => {
      const ids = ["varna", "vashya", "tara", "yoni", "graha_maitri", "gana", "bhakoot", "nadi"];
      const missing = id => unavailable && (id === "vashya" || id === "yoni");
      const rule = { id: "manglik", methodology: "manglik-lagna-v1", source: "Fixture reference" };
      const placement = role => roles[role].profile_id === "b"
        ? { time_certainty: "unknown", manglik: { rule, status: "unavailable", reason: "unknown_time", evidence: [], positions: [] } }
        : { time_certainty: "approximate", manglik: { rule, status: "detected", reason: "approximate_time",
            positions: [2], evidence: [{ planet: "Lagna", fact_id: "f_lagna", candidate_signs: [0] },
              { planet: "Mars", fact_id: "f_mars", candidate_signs: [1] }] } };
      complete({
        placements: { bride: placement("bride"), groom: placement("groom") },
        methodology: "ashtakoota-maitreya8-eight-v1", methodology_revision: "dc468ded92798638f36a318838fc34eaf8623640",
        certainty: "conditional",
        total_half_points: 41, // The incomplete response deliberately contains a contradictory total.
        components: ids.map((id, index) => ({
          id, rule: ["groom_rank", "ordered_vashya", "two_way_tara", "ordered_yoni_28", "natural_friendship", "ordered_gana", "sign_distance", "different_nadi"][index], status: missing(id) ? "unavailable" : "established",
          reason: missing(id) ? "ambiguous" : null,
          max_half_points: 2 * (index + 1), half_points: (unavailable ? [2, null, 6, null, 2, 0, 14, 0] : [2, 4, 3, 2, 4, 10, 0, 16])[index],
        })),
      });
    };
  }),
}));
`;

test(`${engine}: Milan selection and delayed results with isolated fictional scores`, { timeout: 120_000 }, async () => {
  const temp = tmpdir();
  assert.match(temp, /^D:[/\\]/i);
  const prep = await mkdtemp(join(temp, "kundali-milan-browser-"));
  const entry = join(prep, "fixture.js");
  const loader = join(prep, "typescript.cjs");
  const cssLoader = join(prep, "css.cjs");
  const bundle = join(prep, "bundle.js");
  try {
    await writeFile(entry, fixture);
    await writeFile(loader, `
      const ts = require(${JSON.stringify(require.resolve("typescript"))});
      module.exports = function (source) {
        return ts.transpileModule(source, {
          fileName: this.resourcePath,
          compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 }
        }).outputText;
      };
    `);
    await writeFile(cssLoader, 'module.exports = () => "";');
    const compiler = webpack({
      mode: "development", devtool: false, cache: false, entry,
      output: { path: prep, filename: "bundle.js" },
      resolve: { alias: { "@": src }, extensions: [".tsx", ".ts", ".js"], modules: [join(root, "node_modules")] },
      module: { rules: [{ test: /\.tsx?$/, use: loader }, { test: /\.css$/, use: cssLoader }] },
    });
    await new Promise((resolve, reject) => compiler.run((error, stats) => compiler.close((closeError) => {
      if (error ?? closeError) reject(error ?? closeError);
      else if (stats.hasErrors()) reject(new Error(stats.toString("errors-only")));
      else resolve();
    })));
    const browser = await { chromium, webkit }[engine].launch();
    try {
      const heritage = await readFile(join(src, "app", "celestial-heritage.css"), "utf8");
      const styles = await readFile(join(src, "components", "user", "milan-workspace.css"), "utf8");
      const font = join(root, "public", "fonts", "noto-sans-devanagari-devanagari.woff2");
      for (const [locale, width] of [["en", 1024], ["ne", 320], ["en", 320], ["ne", 820], ["en", 1440], ["ne", 390]]) {
        const m = copy(locale);
        const page = await browser.newPage({ viewport: { width, height: 920 }, locale, reducedMotion: "reduce" });
        const errors = [];
        page.on("pageerror", (error) => errors.push(error.message));
        await page.route("https://fixture.invalid/**", async (route) => {
          if (route.request().url().endsWith(`/brand/logo-${locale}-light.svg`)) {
            await route.fulfill({ path: join(root, "public/brand", `logo-${locale}-light.svg`), contentType: "image/svg+xml" });
          } else if (route.request().url().endsWith("/latin.woff2")) {
            await route.fulfill({ path: join(root, "public/fonts/instrument-sans-latin.woff2"), contentType: "font/woff2" });
          } else if (route.request().url().endsWith("/font.woff2")) {
            await route.fulfill({ path: font, contentType: "font/woff2" });
          } else {
            await route.fulfill({ contentType: "text/html", body: `<!doctype html><html lang="${locale}">
              <meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
              <title>Milan fixture</title><main><h1>Synthetic fixture</h1><div id="fixture"></div></main></html>` });
          }
        });
        await page.goto("https://fixture.invalid/");
        await page.addStyleTag({ content: `
          @font-face { font-family: Instrument; src: url("/latin.woff2"); font-weight: 400 700; }
          @font-face { font-family: NotoTest; src: url("/font.woff2"); }
          :root { --kundali-devanagari: NotoTest, sans-serif; --font-instrument-sans: Instrument; --font-jetbrains-mono: monospace; }
          body { margin: 0; }
          ${heritage}\n${styles}
        ` });
        await page.addScriptTag({ path: bundle });
        await page.evaluate((language) => window.renderMilan("A", language), locale);
        const fields = (role) => page.getByRole("group", { name: m[role], exact: true });
        const compare = page.getByRole("button", { name: m.compare, exact: true });
        // WebKit on Windows can skip the first native select in sequential focus.
        if (engine === "webkit") await fields("bride").getByLabel(m.profile).focus();
        else await page.keyboard.press("Tab");
        assert.equal(await fields("bride").getByLabel(m.profile).evaluate((el) => el.matches(":focus-visible")), true);
        await fields("bride").getByLabel(m.profile).selectOption("a");
        await fields("groom").getByLabel(m.profile).selectOption("a");
        await page.getByText(m.sameProfile, { exact: true }).waitFor();
        assert.equal(await compare.isDisabled(), true);
        await fields("groom").getByLabel(m.profile).selectOption("b");
        for (const [role, id] of [["bride", "a"], ["groom", "b"]]) {
          const select = fields(role).getByLabel(m.snapshot);
          assert.equal(await select.locator("option").count(), 2);
          await select.selectOption(`${id}-current`);
        }
        await compare.focus();
        await page.keyboard.press("Enter");
        await page.getByText(m.loading, { exact: true }).waitFor();
        assert.deepEqual(await page.evaluate(() => window.fixtureRoles), {
          bride: { profile_id: "a", snapshot_id: "a-current" },
          groom: { profile_id: "b", snapshot_id: "b-current" },
        });
        await page.evaluate(() => window.completeMilan(false));
        await page.getByText(m.conditional, { exact: true }).waitFor();
        await page.getByText(m.conditionalWindow, { exact: true }).waitFor();
        for (const rule of Object.values(m.rules)) await page.getByText(rule, { exact: true }).waitFor();
        const mars = page.locator("[data-manglik]");
        const y = require(join(src, "i18n", `natal-yogas.${locale}.json`));
        await mars.getByText(y.inside).waitFor();
        await mars.getByText(y.unknown).waitFor();
        await mars.getByText(y.approximate).waitFor();
        const table = page.getByRole("table", { name: m.breakdown });
        assert.equal(await table.getByRole("row").count(), 9);
        const fraction = table.getByText(locale === "ne" ? "१.५" : "1.5", { exact: true });
        assert.equal(await fraction.evaluate((el) => el.getClientRects().length), 1);
        assert.match(await page.locator(".milan-result h3").innerText(), locale === "ne" ? /२०\.५/ : /20\.5/);
        const summary = page.getByRole("region", { name: m.summary.title });
        await summary.getByText(m.summary.source).waitFor();
        await summary.getByText(m.summary.nadiFull).waitFor();
        await summary.getByText(m.summary.bhakootZero).waitFor();
        const checkOverview = async () => {
          const text = await summary.innerText();
          assert.ok(text.includes(m.summary.approximate) && text.includes(m.summary.unknown));
          assert.ok(text.trim().split(/\s+/u).length < 100, text);
        };
        await checkOverview();
        assert.ok((await summary.innerText()).includes(m.summary.total
          .replace("{total}", locale === "ne" ? "२०.५" : "20.5").replace("{full}", locale === "ne" ? "३" : "3")));
        const sections = summary.locator(".milan-summary-groups > div");
        assert.ok((await sections.first().innerText()).includes(m.kootas.varna));
        assert.ok((await sections.last().innerText()).includes(m.kootas.gana));
        const report = page.locator('[data-report="milan"]');
        const exportButton = report.getByRole("button");
        const downloads = [];
        page.on("download", file => downloads.push(file));
        if (width === 320) {
          await exportButton.click();
          await page.waitForFunction(() => window.comparisons === 2);
          assert.equal(await exportButton.isDisabled(), true);
          const pending = page.waitForEvent("download");
          await page.evaluate(() => window.completeMilan(false));
          const file = await pending;
          assert.equal(file.suggestedFilename(), `milan-report-${locale}.pdf`);
          const bytes = await readFile(await file.path());
          assert.equal(bytes.subarray(0, 5).toString(), "%PDF-");
          assert.match(bytes.toString("latin1"), /\/Count 3\b/);
          await exportButton.click();
          await page.waitForFunction(() => window.comparisons === 3);
          await page.evaluate(() => window.completeMilan(true));
          await report.getByRole("alert").waitFor();
          assert.equal(downloads.length, 1);
          await exportButton.click();
          await page.waitForFunction(() => window.comparisons === 4);
          await page.evaluate(() => {
            window.finishLateReport = window.completeMilan;
            window.lastReportSignal = window.comparisonSignal;
          });
        }
        await page.evaluate(() => document.fonts.ready);
        if (process.env.KUNDALI_MILAN_CAPTURE && engine === "chromium") {
          await summary.screenshot({ path: join(temp, `milan-${locale}-${width}.png`) });
        }
        const saved = await fields("bride").getByLabel(m.snapshot).locator("option:checked").innerText();
        assert.match(saved, locale === "ne" ? /०१\/०१\/२०२६/ : /01\/01\/2026/);
        // Windows WebKit can round the reported scroll width up at fractional device zoom.
        const reflow = await page.evaluate(() => ({ viewport: Math.ceil(document.documentElement.getBoundingClientRect().width),
          pageWidth: document.documentElement.scrollWidth,
          overflowing: [...document.querySelectorAll(".milan-workspace, .milan-workspace *")]
            .filter(el => el.getBoundingClientRect().right > Math.ceil(document.documentElement.getBoundingClientRect().width))
            .slice(0, 10).map(el => [el.tagName, el.className, el.getBoundingClientRect().right]),
        }));
        assert.ok(reflow.pageWidth <= reflow.viewport, JSON.stringify(reflow));
        await page.addScriptTag({ path: require.resolve("axe-core/axe.min.js") });
        assert.deepEqual(await page.evaluate(async () => {
          const result = await window.axe.run(document.querySelector(".milan-workspace"), {
            runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa"] },
          });
          return result.violations.map(({ id }) => id);
        }), []);
        await compare.click();
        await page.getByText(m.loading, { exact: true }).waitFor();
        if (width === 320) {
          assert.equal(await page.evaluate(() => window.lastReportSignal.aborted), true);
          await page.evaluate(() => window.finishLateReport(false));
        }
        await page.evaluate(() => window.completeMilan(true));
        await page.getByText(m.noTotal, { exact: true }).waitFor();
        await exportButton.click();
        await report.getByRole("alert").waitFor();
        assert.equal(downloads.length, width === 320 ? 1 : 0);
        await summary.getByText(m.summary.incomplete, { exact: false }).waitFor();
        assert.doesNotMatch(await summary.innerText(), /20\.5|२०\.५/);
        await checkOverview();
        const names = locale === "ne" ? "वश्य र योनि" : "Vashya and Yoni";
        assert.ok((await summary.innerText()).includes(m.summary.reasons.ambiguous.replace("{names}", names)));
        assert.doesNotMatch(await summary.locator(".milan-summary-groups").innerText(), /Vashya|Yoni|वश्य|योनि/);
        assert.ok((await sections.first().innerText()).includes(m.kootas.bhakoot));
        assert.ok((await sections.nth(1).innerText()).includes(m.kootas.nadi));
        if (process.env.KUNDALI_MILAN_CAPTURE && engine === "chromium") {
          await summary.screenshot({ path: join(temp, `milan-incomplete-${locale}-${width}.png`) });
        }
        await page.getByText(m.conditionalWindow, { exact: true }).waitFor();
        await page.getByText(m.conditional, { exact: true }).waitFor();
        assert.equal(await table.getByText(m.reasons.ambiguous, { exact: true }).count(), 2);
        await page.getByRole("button", { name: m.reverse }).click();
        assert.equal(await table.count(), 0);
        assert.equal(await summary.count(), 0);
        assert.equal(await mars.count(), 0);
        await compare.click();
        await page.getByText(m.loading, { exact: true }).waitFor();
        assert.deepEqual(await page.evaluate(() => window.fixtureRoles), {
          bride: { profile_id: "b", snapshot_id: "b-current" },
          groom: { profile_id: "a", snapshot_id: "a-current" },
        });
        await fields("groom").getByLabel(m.snapshot).selectOption("");
        await page.evaluate(() => window.completeMilan(false));
        assert.equal(await table.count(), 0);
        assert.equal(await summary.count(), 0);
        assert.equal(await mars.count(), 0);
        await fields("groom").getByLabel(m.snapshot).selectOption("a-current");
        await compare.click();
        await page.getByText(m.loading, { exact: true }).waitFor();
        await page.evaluate((language) => {
          window.renderMilan("B", language);
          window.completeMilan(false);
        }, locale);
        await page.waitForFunction(() => document.querySelector("select").options.length === 1);
        assert.equal(await table.count(), 0);
        assert.equal(await summary.count(), 0);
        assert.equal(await mars.count(), 0);
        assert.deepEqual(errors, []);
        await page.close();
      }
    } finally {
      await browser.close();
    }
  } finally {
    for (const path of [entry, loader, cssLoader, bundle]) {
      await unlink(path).catch((error) => { if (error.code !== "ENOENT") throw error; });
    }
    await rmdir(prep);
  }
});
