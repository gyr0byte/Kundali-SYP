import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import test from "node:test";
import { chromium } from "playwright";

const output = process.env.KUNDALI_BILLING_OUTPUT;
const web = "http://127.0.0.1:3271";
const api = "http://127.0.0.1:8471";

test("offline checkout, verified periods, history and Admin reconciliation", { skip: !output, timeout: 520000 }, async () => {
  assert.match(output, /^D:[/\\]/i);
  const password = readFileSync(0, "utf8").trim();
  const browser = await chromium.launch({ args: ["--no-proxy-server"] });
  try {
    const errors = [];
    async function login(role, email = "demo-" + role + "@example.com") {
      const page = await browser.newPage({ viewport: { width: 1440, height: 1024 }, reducedMotion: "reduce" });
      page.setDefaultTimeout(100000);
      page.on("pageerror", e => errors.push(e.name));
      await page.route("**/*", route => [web, api].includes(new URL(route.request().url()).origin) ? route.continue() : route.abort());
      await page.goto(web + "/login", { waitUntil: "commit" });
      await page.locator("#login-email").fill(email);
      await page.locator("#login-password").fill(password);
      await page.locator("#login-password").press("Enter");
      await page.waitForURL(url => url.pathname === "/" + role, { waitUntil: "commit" });
      return page;
    }
    const click = (page, name) => page.getByRole("button", { name, exact: true }).first().click();
    const capture = async (page, name, width = 1440) => {
      await page.setViewportSize({ width, height: 1024 });
      await page.evaluate(() => document.fonts.ready.then(() => true));
      await page.screenshot({ path: join(output, name + ".png"), fullPage: true, style: "nextjs-portal{display:none!important}" });
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), name);
      console.log(name);
    };
    async function newUser() {
      const email = crypto.randomUUID() + "@example.com";
      const registered = await fetch(api + "/api/v1/auth/register", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }), redirect: "error",
      });
      assert.equal(registered.status, 201);
      return login("user", email);
    }
    let page = await newUser();
    await click(page, "Membership");
    const purchase = async (scenario, ne = false) => {
      await page.locator("select[name=scenario]").selectOption(scenario);
      await page.getByRole("button", { name: ne ? /प्लस (लिनुहोस्|नवीकरण गर्नुहोस्)/ : /Upgrade to Plus|Renew Plus/ }).first().click();
      const verify = page.waitForResponse(r => r.url().endsWith("/verify") && r.request().method() === "POST");
      await click(page, ne ? "नमुना अर्डर पुष्टि गर्नुहोस्" : "Confirm sandbox order");
      const response = await verify;
      assert.equal(response.status(), 200);
      const result = await response.json();
      await page.locator(".billing [data-state=" + result.state + "]").waitFor();
      return result;
    };
    await page.locator(".billing input[value=mock]:enabled").waitFor();
    await capture(page, "checkout");
    const failed = await purchase("failed");
    assert.equal(failed.state, "failed");
    assert.equal(failed.receipt, null);
    await capture(page, "failed");
    const first = await purchase("completed");
    assert.equal(first.state, "delivered");
    await page.getByText("Plus · Active").waitFor();
    await capture(page, "activation");
    await page.locator("button[lang=ne]").first().click();
    await capture(page, "checkout-ne", 390);
    const second = await purchase("completed", true);
    assert.equal(second.start, first.end);
    assert.notEqual(first.receipt, second.receipt);
    await page.locator(".billing article").filter({ hasText: second.id }).waitFor();
    await capture(page, "history-ne", 320);
    const download = page.waitForEvent("download");
    await click(page, "रसिद डाउनलोड गर्नुहोस्");
    const receipt = readFileSync(await (await download).path(), "utf8");
    assert.ok(receipt.includes(second.id) && receipt.includes("कर बीजक होइन"));
    await page.locator("button[lang=en]").first().click();
    await capture(page, "history");
    await page.close();
    const admin = await login("admin");
    await click(admin, "Billing");
    await admin.locator("select[name=provider]").selectOption("mock");
    await admin.locator("select[name=state]").selectOption("delivered");
    await admin.locator(".billing article").filter({ hasText: second.id }).getByRole("button").click();
    await click(admin, "Recheck provider");
    await click(admin, "Request refund review");
    await click(admin, "Confirm review request");
    await admin.getByText(/Refund review requested/).first().waitFor();
    await capture(admin, "admin-billing");
    await admin.locator("button[lang=ne]").first().click();
    await capture(admin, "admin-billing-ne", 320);
    await admin.setViewportSize({ width: 1440, height: 1024 });
    await admin.locator("button[lang=en]").first().click();
    await click(admin, "Audit logs");
    await admin.getByText("Payment verified", { exact: true }).first().waitFor();
    await admin.getByRole("row").filter({ hasText: "Payment verified" }).filter({ hasText: second.id }).filter({ hasText: "Payment order" }).first().waitFor();
    await admin.close();
    for (const ne of [true, false]) {
      for (const width of [390, 1440]) {
        page = await newUser();
        await click(page, "Membership");
        await page.locator(".billing input[value=mock]:enabled").waitFor();
        if (ne) await page.locator("button[lang=ne]").first().click();
        const tag = (ne ? "ne" : "en") + "-" + width;
        await capture(page, "checkout-" + tag, width);
        const initial = await purchase("completed", ne);
        assert.equal(initial.state, "delivered");
        await page.getByRole("button", { name: ne ? "प्लस नवीकरण गर्नुहोस्" : "Renew Plus" }).waitFor();
        await capture(page, "activation-" + tag, width);
        const renewal = await purchase("completed", ne);
        assert.equal(renewal.start, initial.end);
        await page.locator(".billing article").filter({ hasText: renewal.id }).waitFor();
        await capture(page, "renewal-" + tag, width);
        await page.close();
      }
    }
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
});
