# Celestial Heritage production landing

The App Router root serves the approved English and Nepali landing. The editorial sections render on the server. The chart and Navagraha controls, fixed timing sample, calculation walkthrough and fixed Assistant examples hydrate in scoped islands. Public artwork comes from the existing [R.3 inventory](../../frontend/BRAND-ASSETS.md).

## Routing and metadata

The English canonical is `/` and the Nepali canonical is `/?lang=ne`. Both expose language alternates. Set the server environment variable `KUNDALI_SITE_URL` to the public deployment origin for absolute canonical, alternate and Open Graph URLs. On Vercel the application can use `VERCEL_PROJECT_PRODUCTION_URL` when an explicit origin is unavailable. With neither value, the route keeps relative canonical and alternate links and omits the origin-dependent Open Graph image URL. The share card is `/brand/social.jpg`.

The public sample link opens the existing `/user` workspace, where guests can choose the synthetic chart. Creation, sign-in and account privacy use their existing internal routes and preserve Nepali through `?lang=ne`.

## Demonstration provenance

- Chart and Moon proof use the existing North London fixture in [sample-north-london.ts](../../frontend/src/lib/kundali/sample-north-london.ts). Both interactive chart layouts use the workspace's SVG geometry and the display uses the existing degree formatter.
- [Sample timing](../../frontend/src/lib/landing/sample-timing.json) is a compact serialization of the approved preview's offline output. The original script used the existing `calculate_vimshottari` and `search_ingresses` functions with the North London Moon and chart settings. The fixed UTC window starts on 7 December 2026 and ends on 7 January 2027. Period tuples carry the graha index, exact start, exclusive end and optional children. The active selection is an index path. Only the visual segment widths are calculated in the browser.
- [Assistant passages](../../frontend/src/lib/landing/sample-citations.json) preserve exact project-owned text and the original `moon-en` and `moon-ne` IDs from the approved synthetic [multilingual evaluation fixture](../../backend/tests/fixtures/multilingual-retrieval-v1.json). This is an illustration of the evidence format alongside a computed fact and an abstention. The preview's classical passage remains under the [controlled-demonstration clearance](knowledge-shortlist-review-15.4c.md).

## Verification

Run the [focused browser suite](../../frontend/e2e/landing-browser.test.mjs) against a local production build after loading `scripts/env.ps1`. Set `KUNDALI_LANDING_ORIGIN` to the loopback origin. Set `KUNDALI_LANDING_ENGINES=1` to add Firefox and WebKit. Optional `KUNDALI_LANDING_SCREENSHOTS` and `KUNDALI_LANDING_EVIDENCE` should refer to external D-drive directories. The suite stubs the guest session refresh and blocks other API and external network requests.
