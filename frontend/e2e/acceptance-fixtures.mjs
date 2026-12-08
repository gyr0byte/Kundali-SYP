import assert from "node:assert/strict";

export function mintSession(account) {
  const exp = Math.floor(Date.now() / 1000) + 1800;
  const encode = value => Buffer.from(JSON.stringify(value)).toString("base64url");
  return {
    authenticated: true, user: account, expires_at: exp * 1000,
    access_token: `${encode({ alg: "HS256" })}.${encode({ sub: account.id, role: account.role, exp })}.sig`,
  };
}

const password = "Acceptance fixture password 2026.";

export async function mockAcceptanceSignIn(context, account) {
  let signedIn = false;
  await context.route("**/api/auth/refresh", route => route.fulfill({ json: signedIn ? mintSession(account) : { authenticated: false } }));
  await context.route("**/api/auth/login", async route => {
    assert.equal(route.request().method(), "POST");
    assert.deepEqual(route.request().postDataJSON(), { email: account.email, password });
    signedIn = true;
    return route.fulfill({ json: mintSession(account) });
  });
}

export async function signInWithAcceptanceFixture(page, origin, destination, account, fromLanding = false) {
  if (fromLanding) {
    await page.goto(`${origin}/`, { waitUntil: "commit" });
    await page.getByRole("link", { name: "Sign in", exact: true }).click();
  } else {
    await page.goto(`${origin}/login?redirect=${encodeURIComponent(destination)}`, { waitUntil: "commit" });
  }
  await page.locator("#login-email").fill(account.email);
  await page.locator("#login-password").fill(password);
  await page.locator('form button[type="submit"]').click();
  await page.waitForURL(`${origin}${destination}`, { waitUntil: "commit" });
}

export function acceptanceDasha(snapshot, chart, asOf) {
  const at = year => `${year}-01-01T00:00:00+00:00`;
  const period = (id, level, lord, start, end, children = []) => ({
    period_id: id, level, lord, start_utc: at(start), end_utc_exclusive: at(end), children,
  });
  const pd = period("pd", "PD", "Mars", 1990, 2030);
  const ad = period("ad", "AD", "Sun", 1990, 2030, [pd]);
  const md = period("md", "MD", "Venus", 1990, 2030, [ad]);
  const later = ["Sun", "Moon", "Mars", "Rahu", "Jupiter", "Saturn", "Mercury", "Ketu"]
    .map((lord, index) => period(`md-${index + 2}`, "MD", lord, 2030 + index * 12, 2042 + index * 12));
  return {
    snapshot_id: snapshot, chart_id: chart, timeline_id: "vd_acceptance", method: "vimshottari-v1",
    time_certainty: "exact", is_conditional: false, year_days: 365.25, profile_revision: 1,
    is_current_profile_revision: true, birth_utc: "2015-05-15T13:30:00+00:00", start_utc: at(1990), end_utc_exclusive: at(2126),
    initial_balance: { nakshatra: "Bharani", lord: "Venus", remaining_years: { numerator: 4, denominator: 3 } },
    mahadashas: [md, ...later], lookup: { as_of: asOf, status: "active",
      periods: { mahadasha: md, antardasha: ad, pratyantardasha: pd } },
  };
}

export function acceptancePositions(at) {
  return {
    settings: { ayanamsha: "lahiri", node_type: "mean" }, at_utc: at, julian_day: 2461041.5,
    engine_version: "fixture", ephemeris_source: "swieph",
    positions: ["sun", "moon", "mars", "mercury", "jupiter", "venus", "saturn", "rahu", "ketu"].map((body, sign_index) => ({
      body, longitude: sign_index * 30 + 15, sign_index, speed: 1, motion: "direct", ephemeris_source: "swieph",
    })),
  };
}
