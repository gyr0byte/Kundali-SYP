# V2-K.1 security maintenance · 24 December 2026

This addendum updates the frontend dependency finding at fbc44e3. The [V2-K assessment](v2-k-release-qualification.md) remains a historical record of 16.4.6. The [supervised synthetic demonstration](unified-v2-demonstration.md) remains conditional on the private workstation. The private pilot stays on hold and [commercial release](v2-k-release-checklist.md) stays blocked.

## Version decision

The [support policy](https://nextjs.org/support-policy) lists 16.x as Active LTS. The seven December 15 [upstream advisories](https://github.com/vercel/next.js/security/advisories) below cover 16.0.0 through 16.5.1 and identify 16.5.2 as patched. We pinned [16.5.3](https://github.com/vercel/next.js/releases/tag/v16.5.3), npm's stable latest at review, for both Next and eslint-config-next. The project stays on the same major version.

| Advisory | Review of the previous configuration |
|---|---|
| [GHSA-7v27-pfr2-q832](https://github.com/vercel/next.js/security/advisories/GHSA-7v27-pfr2-q832) | PNG processing can exhaust server memory. No remotePatterns allowlist was configured. Sampled images including marketplace portraits bypass optimization. Recheck all accepted image sources if hosting changes. |
| [GHSA-ccxq-p9j9-rxm5](https://github.com/vercel/next.js/security/advisories/GHSA-ccxq-p9j9-rxm5) | Turbopack trusted compromised certificate authorities when fetching Google fonts. The app layout uses next/font/local. No next/font/google import was found. |
| [GHSA-8887-pcm3-cj28](https://github.com/vercel/next.js/security/advisories/GHSA-8887-pcm3-cj28) | TIFF optimization can cause denial of service. Same-origin untrusted files matter even with default remote settings. No upload handler was found among the Next auth routes. |
| [GHSA-v7pf-f7p7-pj9g](https://github.com/vercel/next.js/security/advisories/GHSA-v7pf-f7p7-pj9g) | Cross-origin prefetch can execute script if untrusted input controls a Link target. Kundali uses App Router and dynamic links. Full input tracing remains open. |
| [GHSA-88fg-wmqf-r2vf](https://github.com/vercel/next.js/security/advisories/GHSA-88fg-wmqf-r2vf) | Automatic HEAD handling can exhaust resources with a continuously producing stream. No such producer was identified in the auth routes. |
| [GHSA-rq6j-fh97-5944](https://github.com/vercel/next.js/security/advisories/GHSA-rq6j-fh97-5944) | Build output under a static root could disclose private artifacts. Both .next and .next-academic sit outside public. |
| [GHSA-v3w4-h9c5-whmh](https://github.com/vercel/next.js/security/advisories/GHSA-v3w4-h9c5-whmh) | Duplicate query values can undermine proxy authorization. No query-based proxy or middleware matcher was found. |

These are version and source checks. They establish neither exploitability nor comprehensive security. The baseline npm audit missed the Next findings and flagged one moderate [semver range parsing issue](https://github.com/advisories/GHSA-rfgr-cjwv-66j6). The lock now uses 6.3.2 in place of 6.3.1 and 7.8.6 in place of 7.8.5 under sharp and is-bun-module. Both full and production-only npm audits returned zero findings after the changes.

Next now requires @swc/helpers 0.5.24, @next/safe-image-optimization 0.0.5 and optional sharp ^0.35.6. The lock includes the matching platform packages, libvips updates and aligned Next compiler, environment and lint plugin. Unrelated fastq and Tailwind resolution churn was excluded. Registry URLs and integrity fields were checked. No application, schema, service worker or authorization logic changed.

## Compatibility and reproduction

Node 24.12.0 satisfies Next's >=20.9.0 requirement. React and React DOM 19.3.0 satisfy ^19.0.0. next-intl 4.14.9 accepts Next ^16.0.0. TypeScript 5.9.3 fits the lint config's >=4.8.4 and <6.1.0 range. ESLint 9.39.5 meets its >=9 peer requirement, though npm warned that this ESLint line is unsupported. Plan a separate lint migration.

The initial install passed but npm ls found missing optional WebAssembly dependencies. The lock now records registry entries for @emnapi/core and @emnapi/runtime 1.11.3 required by the existing optional branches. No new direct dependencies or forced peer overrides. In a fresh D-drive directory with npm 11.6.2, npm ci installed 398 packages. Both npm ls --all and its --package-lock-only variant passed. On Windows npm still labels optional WebAssembly helpers and the SWC postinstall fallback extraneous. The native @swc/core cache permission check failed locally. Next's own Windows compiler and image modules loaded. Other platforms and the optional WASM paths were not qualified.

Use the D-drive environment and a clean copy of the tracked frontend. The checkout's old .playwright-cli test cache denied directory traversal during lint. It was left alone. Point KUNDALI_QUALITY_ARTIFACT and KUNDALI_AI_QUALITY_ARTIFACT at the existing calculation-quality-v1.json and ai-quality-v1.json respectively. From frontend run the following after npm ci.

~~~powershell
npm.cmd ls --all
npm.cmd ls --all --package-lock-only
npm.cmd audit
npm.cmd audit --omit=dev
node --test --test-concurrency=3 "src/**/*.test.mjs"
npm.cmd run lint
npm.cmd run build
node node_modules/typescript/bin/tsc --noEmit --incremental false
~~~

All 159 tests passed in 26 suites with zero skips, including BFF, session and report checks. ESLint passed. Next 16.5.3 built all 31 static pages with Turbopack, Cache Components and Partial Prefetching enabled. A standalone check before route type generation in the clean copy lacked PageProps and LayoutProps. The production build generated them and both build-time and standalone TypeScript passed.

## Connected regression

The first three-panel journey passed. The report test downloaded four files and checked account isolation, then timed out trying to sign in while the second account still had an active session. Login redirects authenticated users. The test now signs out through the UI before returning to the paid account, checks the logout response and waits for the account menu to disappear. The expiry assertion is unchanged.

With separate disposable database permission, the final lockfile digest matched the freshly staged K web cache. The [automated rehearsal](unified-v2-demonstration.md#automated-rehearsal) used loopback Next development mode, synthetic accounts, PostgreSQL 18.4, TLS 1.3, SCRAM and migrations through 0024_growth. Plaintext and wrong-hostname checks failed closed. The production build was tested separately.

| Check | Result |
|---|---|
| unified-connected | Passed. Admin, Astrologer and User flows covered registration, charts, Milan, Panchang, deterministic Assistant facts, mock purchase and replay, consultations, support and analytics. Free D2 and reports returned 403. Another owner's chart and withdrawn evidence returned 404. |
| unified-reports | Passed. Four paid downloads, logout in a second tab, history navigation, identity switch, public-only cache and profile removal after simulated expiry without the refresh cookie. |
| unified-operations | Passed. Transit overlay, consent withdrawal, competing reservations, stale grants, three concurrent mock verification requests producing one renewal, export, erasure and login denial. |
| Recovery | Encrypted sibling restore comparison passed with two delivered mock orders totalling 55,315 paisa, two appointments with zero linked snapshots, two snapshots and one ticket. |
| pwa-unified | Both tests passed on three consecutive runs in a separate fresh K session after the synchronization fix below. |

The initial offline navigation received the online title despite navigator.onLine becoming false. The test now waits for a no-store manifest fetch from the controlling worker to fail before navigation. It still requires the worker response, offline title and guidance, failed offline refresh POST, reconnect and correct cache retirement. The cache held only offline.html and the three brand icons. The worker and three password pages returned no-store and no-referrer on loopback. No runtime caching change.

PDFium and pypdf extracted the following character counts including whitespace. English and Nepali titles were readable.

| Report | Pages | PDFium | pypdf |
|---|---:|---:|---:|
| Kundali EN | 8 | 6,689 | 6,573 |
| Kundali NE | 8 | 6,063 | 5,948 |
| Milan EN | 3 | 2,673 | 2,652 |
| Milan NE | 3 | 2,438 | 2,424 |

The supervisor reported stopped and the application and disposable database listeners were absent. Local evidence remains on D: under the private v2k and v2k1 cache directories. The historical Prototype and its 332 approvals were left untouched and were not independently revalidated. No publication, hosted inference, model installation, external billing or deployment occurred.

This targeted requalification excludes the full backend suite, OS and supply-chain assessment, independent penetration testing, production hosting, native installation, physical devices, tagged PDF accessibility and human language or practitioner review. Recheck current advisories before any exposure. All prior release restrictions remain in force.
