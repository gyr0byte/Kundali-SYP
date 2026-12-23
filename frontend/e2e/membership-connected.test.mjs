import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import test from "node:test";
import { chromium } from "playwright";

const output = process.env.KUNDALI_MEMBERSHIP_OUTPUT;
const web = "http://127.0.0.1:3261";
const api = "http://127.0.0.1:8461";

test("isolated membership lifecycle in both workspaces", { skip: !output, timeout: 540000 }, async () => {
  assert.match(output, /^D:[/\\]/i);
  const password = readFileSync(0, "utf8").trim();
  const browser = await chromium.launch({ args: ["--no-proxy-server"] });
  try {
    const errors = [];
    const login = async role => {
      const page = await browser.newPage({ reducedMotion: "reduce", viewport: { width: 1440, height: 980 } });
      page.setDefaultTimeout(120000);
      page.on("pageerror", error => errors.push(error.name));
      await page.route("**/*", route => [web, api].includes(new URL(route.request().url()).origin)
        ? route.continue() : route.abort());
      await page.goto(web + "/login", { waitUntil: "commit" });
      await page.locator("#login-email").fill("demo-" + role + "@example.com");
      await page.locator("#login-password").fill(password);
      await page.locator("#login-password").press("Enter");
      await page.waitForURL(url => url.pathname === "/" + role, { waitUntil: "commit" });
      return page;
    };
    const click = (page, name) => page.getByRole("button", { name, exact: true }).click();
    const capture = async (page, name, width = 1440) => {
      await page.setViewportSize({ width, height: 980 });
      await page.evaluate(() => document.fonts.ready.then(() => true));
      await page.screenshot({ path: join(output, name + ".png"), fullPage: true, style: "nextjs-portal{display:none!important}" });
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    };
    const mobile = async (page, role) => {
      await page.locator("button[lang=ne]").first().click();
      await page.getByText("प्लस · सक्रिय").waitFor();
      await capture(page, role + "-ne", 390);
      await capture(page, role + "-320", 320);
      await page.locator("button[lang=en]").first().click();
    };
    const user = await login("user");
    await click(user, "Membership");
    await user.getByText("Try Plus for 30 days").waitFor();
    const account = await user.locator(".member-current bdi").innerText();
    await capture(user, "user-free");
    await click(user, "Try Plus for 30 days");
    await user.getByText("Plus · Active").waitFor();
    await capture(user, "user-plus");
    await mobile(user, "user");
    await click(user, "Cancel Plus and return to Free");
    await click(user, "Confirm change");
    await user.getByText("Try Plus for 30 days").waitFor();
    await user.setViewportSize({ width: 1440, height: 980 });
    await user.locator('a[href="/user/panchang"]').first().click();
    await user.locator(".membership-note").first().waitFor();
    await user.locator(".kc-day dl").waitFor();
    await user.close();

    const admin = await login("admin");
    await click(admin, "Subscriptions");
    await admin.locator("#member-id").fill(account);
    await click(admin, "Look up account");
    await click(admin, "Grant demo Plus");
    await click(admin, "Confirm change");
    await admin.getByText("Plus · Active").waitFor();
    await capture(admin, "admin-grant");
    await mobile(admin, "admin");
    await click(admin, "Revoke Plus now");
    await click(admin, "Confirm change");
    await admin.getByText("Grant demo Plus").waitFor();
    await admin.setViewportSize({ width: 1440, height: 980 });
    await admin.locator(".member-audit").getByText("Revoked").first().waitFor();
    await capture(admin, "admin-revoke");
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
});
