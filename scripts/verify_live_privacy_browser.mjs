import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const requireFrontend = createRequire(new URL("../frontend/package.json", import.meta.url));
const { chromium } = requireFrontend("playwright");
const frontend = "http://127.0.0.1:3174";
const backend = "http://127.0.0.1:8174";

class CheckFailed extends Error {}
function check(value, id) { if (!value) throw new CheckFailed(id); }

export function validateAttachment(body, saved, headers, filename) {
  check(body.equals(saved), "identical_browser_attachment");
  check(filename === "kundali-account-export.json", "safe_filename");
  check(/attachment/i.test(headers["content-disposition"] ?? ""), "attachment_header");
  check(/application\/json/i.test(headers["content-type"] ?? ""), "json_header");
  check(/\bno-store\b/i.test(headers["cache-control"] ?? ""), "no_store_header");
  return createHash("sha256").update(body).digest("hex");
}

async function run(input) {
  const { email, password, locale, mode, shots, alias } = input;
  const nepali = locale === "ne";
  const labels = {
    export: nepali ? "JSON डाउनलोड गर्नुहोस्" : "Download JSON",
    delete: nepali ? "खाता मेटाउनुहोस्…" : "Delete account…",
    confirm: nepali ? "खाता स्थायी रूपमा मेटाउनुहोस्" : "Permanently delete account",
    password: nepali ? "हालको पासवर्ड" : "Current password",
    verification: nepali ? "खाता वा पासवर्ड पुष्टि गर्न सकेन" : "could not verify your account or password",
    receipt: nepali ? "तपाईंको खाता मेटियो" : "Your account was deleted",
    signin: nepali ? "साइन इन गर्नुहोस्" : "Sign in",
    title: nepali ? "खाताको गोपनीयता" : "Account privacy",
  };
  const browser = await chromium.launch({ args: ["--disable-breakpad", "--disable-crash-reporter"] });
  try {
    const context = await browser.newContext({
      viewport: nepali ? { width: 375, height: 812 } : { width: 1440, height: 950 },
      reducedMotion: "reduce", timezoneId: "Asia/Kathmandu",
    });
    await context.route(/^https?:/, route => [frontend, backend].includes(new URL(route.request().url()).origin)
      ? route.continue() : route.abort("blockedbyclient"));
    const page = await context.newPage();
    page.setDefaultTimeout(20_000);
    const erasures = [];
    page.on("request", request => {
      if (request.method() === "DELETE" && request.url() === frontend + "/api/auth/account") erasures.push(request);
    });
    await page.goto(frontend + "/login?redirect=" + encodeURIComponent("/privacy?lang=" + locale), {
      waitUntil: "domcontentloaded", timeout: 90_000,
    });
    await page.locator("#login-email").fill(email);
    await page.locator("#login-password").fill(password);
    const login = page.waitForResponse(r => r.url() === frontend + "/api/auth/login");
    await page.locator('form button[type="submit"]').click();
    const authenticated = await login;
    check(authenticated.status() === 200, "browser_login_200");
    const identity = (await authenticated.json()).user;
    check(identity?.id === input.uuid && identity?.email === email &&
      identity?.role === (alias === "practitioner" ? "astrologer" : "user"), "browser_fixture_uuid_role_bound");
    await page.getByRole("heading", { name: labels.title, exact: true }).waitFor();
    await page.locator(`html[lang=${locale}]`).waitFor();
    const accountSection = page.locator('section[aria-labelledby="account-data"]');
    await accountSection.getByText(email, { exact: true }).waitFor();
    const shot = (name, mask = []) => page.screenshot({
      path: join(shots, name), mask, fullPage: true, style: "nextjs-portal { display:none !important }",
    });
    if (mode === "export") {
      const incoming = page.waitForResponse(r => r.url() === backend + "/api/v1/me/export" && r.request().method() === "GET");
      const download = page.waitForEvent("download");
      await page.getByRole("button", { name: labels.export, exact: true }).click();
      const response = await incoming;
      check(response.status() === 200, "browser_export_200");
      const attachment = await download;
      const sha256 = validateAttachment(await response.body(), await readFile(await attachment.path()),
        response.headers(), attachment.suggestedFilename());
      await attachment.delete();
      await shot("privacy-en-desktop.png", [accountSection]);
      return { browser_export: 200, byte_match: true, sha256 };
    }
    check(mode === "erase", "browser_mode");
    const refresh = (await context.cookies(frontend + "/api/auth/refresh")).find(cookie => cookie.name === "kundali_refresh_token");
    check(refresh?.httpOnly, "refresh_cookie_before");
    if (nepali) await shot("privacy-ne-mobile.png", [accountSection]);
    await page.getByRole("button", { name: labels.delete, exact: true }).click();
    const modal = page.getByRole("dialog");
    await modal.waitFor();
    const confirmation = modal.getByRole("checkbox");
    const submit = modal.getByRole("button", { name: labels.confirm, exact: true });
    check(!await confirmation.isChecked() && await submit.isDisabled() && !erasures.length, "explicit_confirmation_required");
    if (alias === "owner") await shot("confirmation-en-desktop.png", [accountSection]);
    await confirmation.check();
    let wrongStatus = null;
    if (alias === "owner") {
      await modal.getByLabel(labels.password).fill("Wrong-" + password);
      const wrong = page.waitForResponse(r => r.url() === frontend + "/api/auth/account" && r.request().method() === "DELETE");
      await submit.click();
      wrongStatus = (await wrong).status();
      check(wrongStatus === 401, "wrong_password_401");
      await modal.getByRole("alert").filter({ hasText: labels.verification }).waitFor();
      check((await context.cookies(frontend + "/api/auth/refresh")).some(cookie => cookie.name === refresh.name),
        "wrong_password_kept_session");
      // Reconfirm account existence independently before sending the intentional success request.
      const stillActive = await context.request.get(backend + "/api/v1/me", {
        headers: { Authorization: "Bearer " + input.old_access },
      });
      check(stillActive.status() === 200 && (await stillActive.json()).id === input.uuid, "wrong_password_account_survived");
    }
    await modal.getByLabel(labels.password).fill(password);
    const confirmed = page.waitForResponse(r => r.url() === frontend + "/api/auth/account" && r.request().method() === "DELETE");
    await submit.click();
    const response = await confirmed;
    check(response.status() === 204 && /no-store/i.test(response.headers()["cache-control"] ?? ""), "bff_delete_204_no_store");
    await page.waitForURL(url => url.pathname === "/account-deleted");
    await page.getByRole("heading", { name: labels.receipt, exact: true }).waitFor();
    await page.locator(`html[lang=${locale}]`).waitFor();
    check(!(await context.cookies()).some(cookie => cookie.name === refresh.name), "refresh_cookie_removed");
    check(await page.getByText(email, { exact: true }).count() === 0, "private_state_removed");
    check(await page.evaluate(() => localStorage.length === 0 && sessionStorage.length === 0), "no_browser_storage");
    if (alias !== "peer") await shot(nepali ? "receipt-ne-mobile.png" : "receipt-en-desktop.png");
    const stale = await context.request.post(backend + "/api/v1/auth/refresh", { data: { refresh_token: refresh.value } });
    check(stale.status() === 401, "old_browser_refresh_401");
    await page.goto(frontend + "/privacy?lang=" + locale);
    await page.getByRole("link", { name: labels.signin, exact: true }).waitFor();
    check(!await page.locator("#data-export").count(), "private_controls_unavailable");
    check(erasures.length === (alias === "owner" ? 2 : 1), "no_destructive_replay");
    return { wrong_password: wrongStatus, browser_delete: 204, old_browser_refresh: 401, no_replay: true };
  } finally {
    await browser.close();
  }
}

async function main() {
  if (process.argv.includes("--self-test")) {
    const assert = requireFrontend("node:assert/strict");
    const data = Buffer.from('{"schema_version":1}');
    const headers = { "content-type": "application/json", "content-disposition": "attachment", "cache-control": "no-store" };
    assert.match(validateAttachment(data, data, headers, "kundali-account-export.json"), /^[a-f0-9]{64}$/);
    assert.throws(() => validateAttachment(data, Buffer.alloc(0), headers, "kundali-account-export.json"), CheckFailed);
    assert.ok(chromium.executablePath());
    process.stdout.write("Browser handoff checks passed\n");
    return;
  }
  let raw = "";
  for await (const chunk of process.stdin) raw += chunk;
  try {
    const result = await run(JSON.parse(raw));
    process.stdout.write(JSON.stringify({ ok: true, result }));
  } catch (error) {
    // Playwright exception messages and transport stacks can contain passwords or payloads.
    process.stdout.write(JSON.stringify({ ok: false, phase: "browser", check: error instanceof CheckFailed ? error.message : "browser_execution",
      exception: error.constructor.name, sqlstate: null }));
    process.exitCode = 1;
  }
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) await main();
