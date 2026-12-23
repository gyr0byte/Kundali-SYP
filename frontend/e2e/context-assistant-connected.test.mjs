import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { chromium } from "playwright";

const output = process.env.KUNDALI_CONTEXT_OUTPUT;
const web = "http://127.0.0.1:3201";
const api = "http://127.0.0.1:8426";

test("contextual conversations on the synthetic academic Prototype", { skip: !output, timeout: 360000 }, async () => {
  assert.match(output, /^D:[/\\]/i);
  const browser = await chromium.launch({ args: ["--no-proxy-server"] });
  try {
    const page = await browser.newPage({ reducedMotion: "reduce", viewport: { width: 1440, height: 960 } });
    page.setDefaultTimeout(90000);
    const errors = [];
    page.on("pageerror", error => errors.push(error.name));
    await page.route("**/*", route => [web, api].includes(new URL(route.request().url()).origin)
      ? route.continue() : route.abort());
    await page.goto(web + "/login");
    await page.locator("#login-email").fill("tier1-viva-user@example.com");
    await page.locator("#login-password").fill(readFileSync(0, "utf8").trim());
    await page.locator("#login-password").press("Enter");
    await page.waitForURL(url => url.pathname === "/user");
    const dialog = page.locator(".context-dialog");
    const close = async () => {
      await page.keyboard.press("Escape");
      await dialog.waitFor({ state: "detached" });
    };
    const ask = async (question, expected) => {
      const count = await dialog.locator("article").count();
      const input = dialog.locator("input");
      await input.fill(question);
      await input.press("Enter");
      const reply = dialog.locator("article > div").nth(count);
      await Promise.race([reply.waitFor(), dialog.locator("[role=alert]").waitFor().then(() => {
        throw Error("Rejected evidence for " + question);
      })]);
      assert.match(await reply.innerText(), expected);
      console.log("Verified", question);
    };
    const capture = async (name, width = 1440) => {
      await page.setViewportSize({ width, height: 940 });
      await page.screenshot({ path: output + "/" + name + ".png", style: "nextjs-portal{display:none!important}" });
    };
    const open = async selector => {
      await page.locator(selector).first().click();
      await dialog.waitFor();
      assert.equal(await dialog.locator("article").count(), 0);
    };
    const select = async label => {
      await page.locator("#active-profile-select").selectOption({ label });
      await page.getByRole("button", { name: label === "Synthetic Window" ? "Calculate Moon range" : "Calculate Chart", exact: true }).click();
      await page.locator("[data-report=kundali]").waitFor();
    };
    await select("Synthetic Ashwini");
    await page.getByRole("button", { name: "D9 · Navamsa", exact: true }).click();
    await open(".context-launch");
    await ask("Mero Chandra kun ghar ma cha?", /Moon.*Aries.*House 9/);
    await ask("And Jupiter?", /Jupiter.*House/);
    await ask("No, D12 please", /D12[^]*Jupiter/);
    await dialog.locator("summary").last().click();
    assert.match(await dialog.innerText(), /parashara-d12-v1/);
    for (const width of [1440, 1280, 820, 768, 390, 320]) {
      await page.setViewportSize({ width, height: 900 });
      assert.ok(await dialog.evaluate(d => d.scrollWidth <= d.clientWidth + 1));
    }
    await page.setViewportSize({ width: 1440, height: 960 });
    await dialog.evaluate(d => { d.style.zoom = "2"; });
    assert.ok(await dialog.evaluate(d => d.scrollWidth <= d.clientWidth + 1));
    await dialog.evaluate(d => { d.style.zoom = ""; });
    await capture("division");
    await ask("D9 or D3?", /Which detail/);
    await dialog.getByRole("button", { name: "D3", exact: true }).click();
    await dialog.getByText(/D3 · Drekkana/).first().waitFor();
    await ask("D60 Moon?", /different selection/);
    await ask("Predict my future", /no verified|qualified human help/);
    await close();
    await page.getByRole("button", { name: "D1 · Natal", exact: true }).click();
    await page.getByText("Natal Yogas · D1", { exact: true }).first().click();
    await open(".context-launch[aria-label*=Gajakesari]");
    await ask("Is it present?", /Gajakesari Yoga · Present/);
    await ask("Manglik ko rule?", /2, 4, 7, 8 or 12/);
    await capture("formation");
    await close();
    await page.locator(".workspace-languages button[lang=ne]").click();
    await open(".context-launch[aria-label*=गजकेसरी]");
    await ask("बुधादित्य योग छ?", /बुधादित्य/);
    await ask("Moon र गुरुको गजकेसरी योग", /गजकेसरी/);
    for (const width of [1440, 1280, 820, 768, 390, 320]) {
      await page.setViewportSize({ width, height: 900 });
      assert.ok(await dialog.evaluate(d => d.scrollWidth <= d.clientWidth + 1));
    }
    await capture("yoga-ne", 390);
    await close();
    await page.setViewportSize({ width: 1440, height: 960 });
    await page.locator(".workspace-languages button[lang=en]").click();
    await select("Synthetic V2E Estimate");
    await page.locator('a[href="/user/assistant"]').filter({ hasText: "Ask Assistant" }).first().click();
    const composer = page.locator("#chat-question");
    await composer.fill("Where is my D7 Moon?");
    await composer.press("Enter");
    await dialog.getByText(/Conditional placements/).first().waitFor();
    await ask("D10 Venus?", /D10[^]*Venus/);
    await page.route("**/divisions/d10", async route => {
      if (route.request().method() !== "GET") return route.continue();
      const response = await route.fetch();
      const data = await response.json();
      await route.fulfill({ response, json: { ...data, is_current_profile_revision: false } });
    });
    await dialog.locator("input").fill("And Mars?");
    await dialog.locator("input").press("Enter");
    await dialog.locator("[role=alert]").waitFor();
    assert.equal(await dialog.locator("article").count(), 0);
    await page.unroute("**/divisions/d10");
    await close();
    console.log("Stale division cleared");
    await composer.fill("Where is my Moon?");
    await composer.press("Enter");
    const response = page.locator(".chat-reply").first();
    const signChoice = page.locator('[data-choice="sign"]');
    await response.or(signChoice).first().waitFor({ timeout: 15000 });
    if (await signChoice.isVisible()) await signChoice.click();
    await response.waitFor();
    await composer.fill("What does Mercury represent?");
    await composer.press("Enter");
    const evidence = page.locator(".chat-evidence").last();
    await evidence.locator("summary").click({ timeout: 20000 });
    await evidence.locator("code").first().waitFor();
    assert.ok((await page.locator(".chat-passage").last().innerText()).length > 10);
    console.log("Verified natal conversation and approved Mercury citation after contextual chat");
    await page.locator("#workspace-navigation button").first().click();
    await select("Synthetic Window");
    await page.getByRole("button", { name: /D12 ·/ }).first().click();
    await open(".context-launch");
    await ask("Moon house?", /Houses require a birth time/);
    await close();
    const navigate = async name => page.locator('#workspace-navigation a[href="/user/' + name + '"]').click();
    await navigate("milan");
    const role = async (name, label) => {
      await page.locator("select[name=" + name + "_profile]").selectOption({ label });
      await page.locator("select[name=" + name + "_snapshot]").selectOption({ index: 1 });
    };
    await role("bride", "Synthetic Ashwini");
    for (const groom of ["Synthetic Companion", "Synthetic Window"]) {
      await role("groom", groom);
      await page.locator(".milan-actions [type=submit]").click();
      await open(".milan-workspace .context-launch");
      await ask("Total score?", groom.endsWith("Window") ? /requires all eight|incomplete|unavailable|cannot|missing|no total/i : /18.5/);
      await ask("Nadi kati?", /Nadi/);
      await ask("Highest and lowest?", /Nadi/);
      await capture(groom.endsWith("Window") ? "incomplete" : "milan");
      await close();
    }
    await navigate("panchang");
    const jump = page.locator('.kt-workspace input[maxlength="10"]');
    await jump.fill("2026-12-13");
    await jump.press("Enter");
    await open('.context-launch[aria-label*="2026-12-13 AD"]');
    await ask("Tithi ra nakshatra?", /Tithi[^]*Nakshatra/);
    await ask("सूर्योदय र sunset", /sunrise[^]*sunset/);
    await ask("Transitions", /Provisional transitions/);
    await capture("day");
    await close();
    await page.locator(".kt-workspace select").nth(2).selectOption({ label: "Synthetic Ashwini" });
    await open('.kc-event .context-launch[aria-label*="Synthetic Ashwini"][aria-label*=Jupiter]');
    await ask("When is this station?", /Retrograde station[^]*06:15:57/);
    await ask("Natal overlay", /From Lagna[^]*natal Moon/);
    await capture("station", 390);
    await close();
    await page.setViewportSize({ width: 1440, height: 960 });
    await jump.fill("2026-12-11");
    await jump.press("Enter");
    await open('.context-launch[aria-label*="2026-12-11 AD"]');
    await ask("Tomorrow's tithi?", /different selection/);
    await close();
    await navigate("transits");
    await page.getByRole("button", { name: "Upcoming ingresses", exact: true }).click();
    await page.locator('input[name="start"]').fill("2026-12-01");
    await page.getByRole("button", { name: "Find ingresses" }).click();
    await open("td .context-launch");
    await ask("When is this ingress?", /Sign ingress/);
    await capture("ingress");
    await close();
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
});
