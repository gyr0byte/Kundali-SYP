# Calculation quality evaluation

The Admin workspace shows an offline report built exclusively from synthetic inputs and small published reference extracts. The report concerns deterministic computation under stated conventions. It provides no evidence of predictive validity for traditional interpretations.

## Evidence inventory and fixture design

The fixture manifest has 24 synthetic natal cases and 63 targeted probes, including explicit availability entries. The natal cases cover the four supported ayanamshas, mean and true nodes, Whole Sign houses, three Dasha year lengths, two hemispheres, near-polar latitudes, the longitude wrap, historical and modern Nepal time, DST, and equivalent UTC instants. The three public London, Sydney, and Tokyo engine snapshots supply additional golden comparisons with source-fixture digests. The separate private Hamro Patro benchmark is excluded. Its earlier reported convention differences and unresolved offsets do not contribute to the dashboard.

| Evidence class | What is compared | Scope |
| --- | --- | --- |
| Mathematical | Hand-derived civil offsets and Gregorian/JD arithmetic, modular angles and houses, rational Nakshatra/Pada and divisional bounds, node opposition, Dasha chronology, and the selected dignity rule. | IANA expectations share the same rule release as the application. Dignity categories follow the named classical convention. |
| Same engine | Existing chart output against direct Swiss native calls for sidereal longitude, speed, direction, ayanamsha, Lagna, and Moon classification. A separate raw-native minute scan brackets five ingresses, including direct and retrograde cases at wrap or sign edges. | The comparator shares the native library, files, and supported fallback. This measures integration and convention handling. |
| Independent | Three Moon longitudes from JPL Horizons and four paired dates from the Embassy of Nepal in Cairo. | Moon comparison covers geocentric apparent tropical ecliptic-of-date longitude only. The published date pairs are check points, with possible upstream calendar-source overlap. |
| Regression and consistency | Stored public golden charts, repeated calls around a mode switch, equivalent UTC input, chart-label isolation, disputed BS handling, and bounded Moon-window behavior. | Stable results are an engineering check. The Moon-window still relies on its documented motion assumption. |

The existing calculation catalogue and engineering-only boundaries are documented in the [engine architecture](calc-engine.md), [enhanced calculation specification](enhanced-calculation-specification.md), [divisional charts](divisional-charts.md), and [dignity contract](planetary-dignity.md). Existing tests also exercise the calendar table exhaustively for round trips, transit station behavior and other solver edges. Those test counts are separate from the report’s numerical denominators.

### Independent source provenance

The three Moon longitudes are the point facts already exercised by the Moon-window unit tests. A bounded re-query on 2026-12-10 returned exactly those values. Use NASA/JPL Horizons API `1.2`, DE441, target `301`, Earth center `500@399`, `EPHEM_TYPE=OBSERVER`, quantity `31`, extra precision, CSV, UT output, January 1 through January 3, 2000 at 00:00 in one-day steps. The raw response SHA-256 is `781f67e8bcf5d8e7eb4f92a4f9e362ec022b86b25b8afc686988de0729c22dd0`. Only the three numerical extracts and source metadata are versioned. JPL’s data-use guidance permits public-domain data reuse with attribution. Horizons and the native Swiss calculation can differ in precession, time handling, and physical models. This sample qualifies a small tolerance comparison of the matched quantity. [Horizons API](https://ssd-api.jpl.nasa.gov/doc/horizons.html) · [Observer quantity 31](https://ssd.jpl.nasa.gov/horizons/manual.html#obsquan) · [JPL data use](https://ssd.jpl.nasa.gov/faq.html)

The four civil date pairs are factual extracts from the Cairo Embassy BS 2083 schedule. Kathmandu offsets use IANA 2026e, including the 5:41:16 local mean time, 5:30 historical offset, and modern 5:45 offset. North American DST checks use the same tzdb release with independently derived expected times and day lengths. [Cairo schedule](https://eg.nepalembassy.gov.np/pages/holidays/) · [IANA Asia](https://data.iana.org/time-zones/tzdb-2026e/asia) · [IANA North America](https://data.iana.org/time-zones/tzdb-2026e/northamerica)

## Thresholds and results

Circular differences are reduced modulo 360° and measured along the shorter arc. Dated instants are normalized to UTC before subtraction. Exact categories have no numerical tolerance. The Lagna sign comparison withholds classification within 0.5° of a sign edge, and the derived Moon classification considers both sides of the stored six-decimal envelope. The ingress comparison measures distance to the later reference tick and separately requires the event to lie within the minute bracket. Values at the threshold are allowed.

| Metric | Comparable count | Threshold | Maximum discrepancy |
| --- | ---: | --- | ---: |
| Sidereal planetary and node longitude, same engine | 216 | 0.01° | 0.0000004992027° |
| Ayanamsha, same engine | 24 | 0.01° | 0° |
| Lagna longitude, same engine | 24 | 0.01° | 0.00000043736834° |
| Lagna sign, same engine | 23 | Exact | 23 matched, one boundary case excluded |
| Moon Nakshatra and Pada, same engine | 24 | Exact | 24 matched |
| DE441 tropical Moon longitude | 3 | 0.01° | 0.00003494631543° |
| Published BS to Gregorian dates | 4 | Exact | 4 matched |
| Opening Dasha boundary, rules and matching year length | 3 | 1 day | 0 days |
| Ingress time to later scan tick, same engine | 5 | 60 seconds and enclosed by tick bracket | 49.856 seconds |

Both runs have 1,241 observations, including 1,229 comparable observations. Engine 0.2.0 passed 1,227 and failed two. Engine 0.2.1 passed all 1,229. Five are inconclusive, three lack a matched reference, one is incompatible, one was unrun, and two are unqualified in each report. Twenty-two natal runs reported Swiss files, one mixed sources, and one Moshier. The report provides means, medians, maxima and exceeded counts per compatible metric and tolerance. The small independent sample and native rounding differences cannot support a population-level accuracy estimate.

### Exact Pada classification defect

Engine 0.2.0 used rounded Nakshatra and Pada widths, and subtracting the rounded Nakshatra start could put the remainder below an exact edge. The unchanged `pada-bharani-exact-edge` probe at `20°` changed from `1/2` to the expected `1/3`, and `pada-mrigashira-exact-edge` at `60°` changed from `4/2` to the expected `4/3`. These were the only observation changes across the same manifest, references, and thresholds. The original 0.2.0 report from `8d1041091552cf152283dd81a3f9bf2844dc9e80` is preserved in the local report directory under `history-0.2.0/` with evidence SHA-256 `9e80488775db69e91b75e48514c8b4451716174b82d7b35219831e207d7c2bba`. The report reader marks it stale for engine and source-code changes.

Engine 0.2.1 uses the half-open bin `floor(3 × longitude / 10)` with integer arithmetic. It interprets canonical stored values as exact decimals and other normalized binary64 inputs as their exact ratios. A boundary scan found 18 misclassified exact six-decimal values, at `20° + 40° × k` and `30° + 40° × k` for `k` from 0 to 8, and seven misclassified nearest binary64 neighbors of nonrepresentable edges. The stored cases changed only Pada.

The engine version participates in new chart identity. Reopened 0.2.0 snapshots still return their original facts. Dasha validates their Moon label with the recorded convention and retains the same Nakshatra-based timeline. Assistant grounding withholds an affected historical Pada, and saved answers that rely on it become unavailable. Existing review packets and decisions retain their recorded evidence and digest. A new placement packet or a new verification decision requires the recorded placement to pass the current check. Divisional and Milan eligibility continue to use the saved longitude and the same six-decimal uncertainty envelope for both versions.

## Reproduction and serving

From `backend`, with the existing D: environment and project virtual environment, generate `D:/DevCache/Kundali/calculation-quality/calculation-quality-v1.json` using `python -B -m app.calculation_quality.runner --commit <verified-full-sha>`. The runner publishes atomically and exits 1 for measured failures, while keeping the report available for inspection. A repeated run against the same sources and installed environment produces the same evidence digest. Generation time and Git attribution change only the outer report checksum.

The version 1 manifest pins reference metadata, cases, and thresholds. The report records verified values and excluded observations, recalculates aggregate consistency on load, and binds fixture, source-code, calendar, timezone, native binary, Python binding, and ephemeris data versions or digests. A checksum verifies artifact integrity. Source provenance and method establish the scope of the comparison. Source-code identity includes the evaluator and calculation modules.

Provision the generated report in an operator-controlled read-only directory and set `CALCULATION_QUALITY_REPORT_DIR` for the API process. The endpoint `GET /api/v1/admin/calculation-quality` reads only the named report file at that location. It requires `ADMIN_CALCULATION_QUALITY_READ` and returns `Cache-Control: no-store`. The request cannot specify a path or trigger execution. The file limit is 768 KiB, and each process admits four concurrent report reads. Missing, invalid, unsupported-version, stale and current are explicit states. Stale results are shown as earlier evidence with reason codes, and a runtime restart refreshes the installed-configuration inventory after file or native library changes. Operational settings require no database migration. Local artifacts and raw reference responses stay on D:.

Milan remains unqualified pending approved scoring methodology, embedded table rights and independent ordered practitioner fixtures. Panchang remains unqualified pending the Nepal horizon convention, independent dated evidence, and continuous bounds over the complete effective motion chain. [Milan eligibility](milan-eligibility-contract.md) · [Panchang validation](panchang-convention-validation.md)
