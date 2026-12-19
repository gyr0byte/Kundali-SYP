import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { chromium } from "playwright";

const web = "http://127.0.0.1:3201";
const api = "http://127.0.0.1:8426";
const subscription = process.env.KUNDALI_PROTOTYPE_TRANSIT_SUBSCRIPTION;

test("Prototype Moon ingress survives bilingual inbox changes", {
  skip: !subscription, timeout: 420000,
}, async () => {
  const password = readFileSync(0, "utf8").trim();
  assert.ok(password);
  const browser = await chromium.launch({ args: ["--no-proxy-server"] });
  try {
    let identity;
    let originalRead;
    for (const [lang, width, timezoneId] of [["en", 1440, "UTC"], ["ne", 390, "Asia/Kathmandu"]]) {
      const t = JSON.parse(readFileSync(`src/i18n/transit.${lang}.json`, "utf8"));
      const context = await browser.newContext({
        viewport: { width, height: 900 }, timezoneId, reducedMotion: "reduce",
        isMobile: width < 500, hasTouch: width < 500,
      });
      await context.route("**/*", route => [web, api].includes(new URL(route.request().url()).origin)
        ? route.continue() : route.abort());
      const page = await context.newPage();
      page.setDefaultTimeout(90000);
      const errors = [];
      page.on("pageerror", e => errors.push(e.name));
      await page.goto(web + "/login?redirect=%2Fuser");
      await page.locator("#login-email").fill("tier1-viva-user@example.com");
      await page.locator("#login-password").fill(password);
      await page.locator("form button[type=submit]").click();
      await page.waitForURL(url => url.pathname === "/user");
      if (lang === "ne") {
        await page.getByRole("button", { name: "नेपाली", exact: true }).click();
        await page.locator('[aria-controls="workspace-navigation"]').press("Enter");
      }
      const inbox = () => page.waitForResponse(r => r.request().method() === "GET" &&
        r.url().startsWith(api + "/api/v1/alerts/notifications?"));
      const initial = inbox();
      await page.locator('#workspace-navigation a[href^="/user/notifications"]').click();
      const response = await initial;
      assert.equal(response.status(), 200);
      const matches = (await response.json()).items.filter(item => item.subscription_id === subscription);
      assert.equal(matches.length, 1);
      const item = matches[0];
      assert.equal(item.event.event_type, "ingress");
      assert.equal(item.event.body, "moon");
      assert.equal(item.event.event_id, "ingress-v1:moon:lahiri:mean:0:direct:1797676094381");
      assert.equal(Date.parse(item.event.at_utc), 1797676094381);
      assert.deepEqual([item.event.from_sign_index, item.event.to_sign_index], [11, 0]);
      assert.deepEqual([item.lagna_house, item.moon_house], [5, 1]);
      originalRead ??= item.read_at !== null;
      assert.equal(item.read_at !== null, lang === "ne" ? !originalRead : originalRead);
      identity ??= item.id;
      assert.equal(item.id, identity);
      const row = page.locator(".workspace-inbox-list li").filter({
        has: page.locator(`time[datetime="${item.event.at_utc}"]`),
      });
      await row.waitFor();
      const content = await row.innerText();
      assert.ok(content.includes(t.events.ingress) && content.includes(t.personal));
      assert.ok(content.includes("→"));
      const displayed = await row.locator("time").innerText();
      assert.match(displayed, lang === "ne" ? /१६:१३.*Asia\/Kath?mandu/ : /10:28.*UTC/);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
      const read = item.read_at === null;
      const update = page.waitForResponse(r => r.request().method() === "PATCH" &&
        r.url() === api + "/api/v1/alerts/notifications/" + identity);
      await row.getByRole("button", { name: new RegExp(read ? t.markRead : t.markUnread) }).press("Enter");
      const changed = await update;
      assert.equal(changed.status(), 200);
      assert.equal((await changed.json()).read_at !== null, read);
      await page.locator(`.workspace-inbox-list li[data-unread="${!read}"]`).first().waitFor();
      const filtered = inbox();
      await page.locator("#transit-inbox-state").selectOption(read ? "read" : "unread");
      const pageOfItems = await filtered;
      assert.equal(new URL(pageOfItems.url()).searchParams.get("state"), read ? "read" : "unread");
      assert.ok((await pageOfItems.json()).items.some(x => x.id === identity));
      await row.waitFor();
      const refreshed = inbox();
      await page.reload();
      const saved = (await (await refreshed).json()).items.find(x => x.id === identity);
      assert.equal(saved.read_at !== null, read);
      assert.deepEqual(errors, []);
      await context.close();
    }
  } finally {
    await browser.close();
  }
});
