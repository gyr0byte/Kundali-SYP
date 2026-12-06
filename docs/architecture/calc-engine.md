# Calculation Engine Architecture

The Kundali Calculation Engine is a deterministic astronomical pipeline. It computes Vedic birth charts and outputs structured **Chart Facts** without relying on heuristics or artificial intelligence. Per the project boundary rules, this engine never imports from or depends on the AI interpretation layer.

---

## 1. Calculation Pipeline

```
Birth Input (Date, Local Time, Lat/Lon, Timezone or Offset)
    │
    ▼
[timeconv.py]
    ├── Validate latitude (-90..90) & longitude (-180..180)
    ├── Disambiguate local time (reject DST gaps & overlaps)
    ├── Convert to UTC timestamp
    └── Compute Julian Day (UT) via Swiss Ephemeris (swe_julday)
    │
    ├──────────────────────────────┬──────────────────────────────┐
    ▼                              ▼                              ▼
[ayanamsha.py]             [ephemeris.py]                   [houses.py]
Select Sidereal Mode       Compute Sidereal Positions       Compute Sidereal Lagna
(Lahiri / Raman / KP)      Sun..Saturn, Rahu, Ketu          via Whole Sign system
under SWE_LOCK             Retrograde & Speed flags         under SWE_LOCK
    │                              │                              │
    └──────────────────────────────┼──────────────────────────────┘
                                   ▼
                            [nakshatra.py]
                            Map Longitudes to 27 Nakshatras & 4 Padas
                            (Ashwini..Revati, 13°20' span, 3°20' pada)
                                   │
                                   ▼
                              [facts.py]
                            Construct Immutable ChartFacts Document
                            - Stable fact IDs (f_lagna, f_sun..f_ketu)
                            - Boundary sensitivity flag (f_lagna_sensitivity)
                            - Ephemeris source provenance ("swieph" | "moshier" | "mixed")
```

---

## 2. Default Conventions & Presets

1. **Ayanamsha:** Default is `Lahiri` (Chitrapaksha default, `SE_SIDM_LAHIRI`).
2. **House System:** Default is `Whole Sign` (`b'W'`). The entire 30° zodiac sign containing the Ascendant is House 1; the next sign is House 2, wrapping through House 12.
3. **Lunar Nodes (Rahu / Ketu):**
   * Default: `Mean Node` (`SE_MEAN_NODE`), per standard textbook convention.
   * Configurable: `True Node` (`SE_TRUE_NODE`), used by popular South Asian apps such as Hamro Patro.
   * Ketu is strictly computed as $(Rahu + 180^\circ) \pmod{360^\circ}$.
   * Both nodes are always flagged as retrograde.
4. **Presets:** A documented `"hamro_patro_compat"` preset is available (`node_type: TRUE`, `ayanamsha: LAHIRI_1940`), but default remains standard Lahiri and Mean Node.
5. **Ephemeris Data Files:** Swiss Ephemeris .se1 data files from the official repository (`sepl_18.se1`, `semo_18.se1`, `seas_18.se1`) in `backend/ephe/`. When files are missing, the library can fall back to Moshier and reports the aggregate source in the metadata.
6. **Thread-Safety Lock:** Swiss Ephemeris C-library maintains global sidereal state (`swe_set_sid_mode`). All calls mutating or reading sidereal mode are synchronized under a module-level lock (`SWE_LOCK` in `app/calc/ayanamsha.py`) to guarantee multi-threaded isolation.

---

## 3. Chart Facts Schema & Fact IDs

The engine emits an immutable `ChartFacts` document validated via Pydantic v2:

* **Chart Identification:** `chart_id` and `engine_version`.
* **Metadata Provenance (`ChartMetadata`):**
  * `ephemeris_source`: `"swieph"`, `"moshier"`, or `"mixed"` when body results report both sources.
  * `julian_day`: Julian Day UT float.
  * `utc_offset_hours`: Explicit UTC offset.
  * `datetime_utc_iso`: ISO-8601 UTC timestamp.
* **Stable Fact IDs:**
  * `f_lagna`: Ascendant fact containing sign, sign index (0-11), degree in sign, absolute longitude, nakshatra, and pada.
  * `f_sun`, `f_moon`, `f_mars`, `f_mercury`, `f_jupiter`, `f_venus`, `f_saturn`, `f_rahu`, `f_ketu`: Planetary placement facts with sign, sign index, house (1-12), degree in sign, absolute longitude, nakshatra, pada, retrograde flag, and daily speed.
  * `f_lagna_sensitivity`: Conditional sensitivity fact emitted only when Lagna is within 0.5° of a sign boundary.

---

### Chart result identity

The profile chart endpoint returns `c_` followed by the first 32 lowercase hex digits
of SHA-256 over a versioned identity payload. The payload contains `identity_version`
(currently `1`), the Kundali engine version, resolved settings, chart metadata
(UTC birth instant, Julian Day UT, UTC offset, and aggregate ephemeris source),
normalized latitude and longitude, the ordered final chart facts at their existing
precision, and the native source flag reported for each body. Ketu inherits Rahu's
source. The per-body map distinguishes results that both report aggregate `"mixed"`.
The serialization is UTF-8 JSON with sorted object keys, compact separators, and
finite numeric values.

Profile and owner IDs, labels, persistence timestamps, installation paths, and the
chart ID itself are excluded. Equal effective birth inputs and chart results share
an ID, including across profiles. An edit to profile metadata alone leaves the ID
stable. The ID contains no plaintext birth values and carries no authorization.
Previous profile-calculation IDs use a different digest format and are not reused.
Callers should treat IDs as opaque strings. The CLI and fixtures can still supply
explicit IDs. Ephemeris file versions or byte content are not independently
fingerprinted when the reported native source and canonical result agree.

### Persistent chart snapshots

`POST /api/v1/profiles/{profile_id}/chart` retains its calculation response body and returns an owner-scoped snapshot URL in `Location`. `GET /api/v1/charts/{snapshot_id}` reads the stored result by its opaque UUID, returns the typed `chart.facts` with their units, and marks whether the source profile revision is still current at read time. Responses use `Cache-Control: no-store`. Other owners receive `404` even if their own chart has the same deterministic fingerprint.

Each stored v1 document contains the original engine fingerprint, resolved settings, engine version, aggregate ephemeris provenance, and typed facts in engine order. Angles are in degrees and planetary speed is in degrees per day. The authenticated Fernet document includes its snapshot and profile identities. Keeping the versioned facts inline protects the whole result without duplicating raw profile fields or exposing per-fact metadata in plaintext. A keyed lookup digest includes the profile ID, so the storage index does not reveal equal fingerprints across profiles. The snapshot UUID, profile reference/revision, schema version, creation time and digest remain available to the database. Recovering or rotating the Fernet key must account for both ciphertext and its keyed lookup digest.

Repeated results reuse the same row within a profile revision and snapshot schema version. The preparation read transaction ends before native calculation. A short PostgreSQL parent-row lock serializes snapshot insertion with profile edits and deletions, and the uniqueness constraint is the final duplicate guard. Every successful profile PATCH advances the revision, including metadata-only edits. A stale calculation returns `409 PROFILE_CHANGED` and writes nothing. Historical snapshots remain until the parent profile is deleted, which cascades to snapshots and their embedded facts. Snapshot history is accessible by UUID only, with no listing UI. Several snapshots can match the current profile revision, including results from earlier engine versions or different settings. Direct SQL edits to birth data must preserve the revision contract. Snapshot documents contain natal or Moon-only calculations. The Dasha timeline is computed separately by the backend module.

### Bikram Sambat civil dates

Birth profiles accept Gregorian (AD) and Nepali Bikram Sambat (BS) dates as
`YYYY-MM-DD`, including Devanagari digits. The backend stores the entered
calendar and date, canonicalized to ASCII digits, and encrypts both the entered
date and normalized Gregorian date. The calendar module provides conversion in
both directions. Calculation uses the normalized AD date and then applies the
existing local-time, timezone, and astronomical pipeline.

Kundali calendar data version `kundali-bs-v1` uses the 11 KiB CSV distributed
with [sambat 0.1.0](https://pypi.org/project/sambat/0.1.0/), pinned to
[`32014630fb0fd63937736f4fe3b9d81d519b0d17`](https://github.com/rjach/sambat/tree/32014630fb0fd63937736f4fe3b9d81d519b0d17/data).
The CSV is redistributed under Apache License 2.0 with the upstream LICENSE
and NOTICE. Python's standard library reads the local file at runtime. The
backend wheel and source distribution include all three files. The upstream
project has a short release history, so Kundali pins the data and checks
reference dates before changing versions.

Upstream checked BS 2081 against Surya Panchanga and 2082–2083 against Nepal's
national Panchang. Earlier rows largely reflect agreement among published
software tables, many of which share ancestry. The supported span is
**BS 1975-01-01 through 2083-12-30**, corresponding to
**AD 1918-04-13 through 2027-04-13**, inclusive. Both directions reject the
following intervals because the source tables disagree on their month
boundaries.

| Excluded BS months | Excluded AD dates, inclusive |
| --- | --- |
| 1989 months 7–8 | 1932-10-17 to 1932-12-14 |
| 1991 months 8–9 | 1934-11-16 to 1935-01-13 |
| 1993 months 3–4 | 1936-06-14 to 1936-08-15 |
| 2004 months 9–10 | 1947-12-16 to 1948-02-12 |

Nepal Rastra Bank's Jestha 2062 interest-rate report pairs `2062/02/01`
with May 15, 2005, in two bank entries and `2062/02/05` with May 19,
2005, in another. It also pairs `2062/01/01` with April 14, 2005. This
contemporaneous official record supports the pinned civil boundary of May 14
as Baishakh 31 and May 15 as Jestha 1. The NTA archive lists a Baishakh
report ending May 14, but its listing starts April 15, so it does not
establish the starting day. Dates beyond the table are rejected without
extrapolation.
[Nepal Rastra Bank report](https://www.nrb.org.np/contents/uploads/2019/12/Interest_Rate_Structure_of_Commercial_Banks-2062-02.pdf),
[NTA report index](https://old.nta.gov.np/mispdf),
[Upstream provenance and discrepancies](https://github.com/rjach/sambat/blob/32014630fb0fd63937736f4fe3b9d81d519b0d17/data/README.md).

Reference tests use published dates from the UNCTAD/ICC Nepal holiday
schedule, Nepal Rastra Bank, Nepal's Ministry of Foreign Affairs, and Nepal's
diplomatic missions in Tokyo, Cairo and Kolkata. Round-trip tests also cover
every supported day. These checks verify the reference dates and internal
consistency. Most early dates remain supported by table consensus.
[UNCTAD/ICC holiday schedule](https://unctad.org/system/files/official-document/iteiia20032_en.pdf),
[Ministry earthquake report](https://mofa.gov.np/content/211/post-earthquake-relief--rehabilitation-and-reconstruction-measures-government/),
[Tokyo holiday schedule](https://giwmscdnone.gov.np/media/pdf_upload/Holidays_tfzd83p.pdf),
[Cairo holiday schedule](https://eg.nepalembassy.gov.np/pages/holidays/),
[Kolkata holiday schedule](https://giwmscdntwo.gov.np/media/pdf_upload/Image_003_6ifesjj.pdf).

Initial verification passed 97 backend tests and 23 frontend tests. The
targeted calendar review passed 31 tests and verified the CSV and attribution
files in the source distribution, direct wheel, and wheel rebuilt from the
source distribution. An isolated wheel import successfully converted
`2062-02-01` to `2005-05-15`.

A legacy BS profile without an encrypted AD date remains pending until its
owner reviews and successfully saves it. Unsupported dates return a safe
validation error and leave the profile unchanged. A successful save uses the
existing revision mechanism. Historical snapshots retain their recorded facts.

### Birthplace selection and historical timezones

The authenticated `POST /api/v1/birthplaces/search` accepts a JSON `query`
of 2–80 characters with at least one letter and returns up to 12 results with
`Cache-Control: no-store`. It searches the packaged Nepal subset by primary or
alternate name, then prefix or word prefix. A name followed by an
administrative area, such as `Rampur Udayapur`, narrows matching places.
Population, normalized name and
GeoNames ID break ties. Administrative names and coordinates distinguish
places with the same name. Devanagari names come from the source's untagged
alternate-name field and can include variants from more than one language.

The source is the GeoNames Nepal country extract dated 2026-11-27, licensed
under CC BY 4.0. The 3,459,581-byte archive produces a 282,413-byte compressed
table of 10,284 populated places. The extraction retains named towns, villages
and selected localities with aliases or population, along with available
administrative context from the same archive. Places missing from the subset,
including border records whose source timezone is outside Nepal, can be added
manually with verified coordinates and an IANA timezone.
[Dataset attribution and source checksum](../../backend/app/geo/data/ATTRIBUTION.md),
[reproducible extraction](../../scripts/build_nepal_gazetteer.py).

`POST /api/v1/profiles` and `PATCH /api/v1/profiles/{profile_id}` accept an
optional numeric `location_id`. The server replaces any submitted location
name, coordinates, and timezone with the resolved record. Manual entry retains
the existing validation rules. Profiles store the same encrypted fields and
revision as before. Saved profiles and chart calculations are independent of
the gazetteer. No database migration is needed.

After BS-to-AD normalization, the time conversion layer uses Python
`zoneinfo` with pinned `tzdata==2026.5` (IANA release 2026e). The same data is
read on Windows and deployment hosts regardless of the system timezone
database. IANA records `Asia/Kathmandu` as UTC+05:41:16 before 1920,
UTC+05:30 until 1986, and UTC+05:45 from 1986. The 1920 rollback repeats
23:48:44 through 23:59:59 on December 31, 1919. The 1986 change skips
00:00:00 through 00:14:59 on January 1. The same validation rejects
international clock gaps and overlaps. Kundali does not choose a fold for
an ambiguous birth time.

Historical rules describe representative locations. Coverage is less
complete before 1970 and can be corrected in later releases. A tzdata
upgrade that changes the resolved UTC instant also changes the chart
fingerprint and its snapshot lookup key, even within the same profile
revision. Snapshots record the resolved UTC instant and offset. The tzdata
release is pinned for the deployment but is not recorded per snapshot or
included independently in the fingerprint. A release change that produces
the same result can reuse the same snapshot. Historical snapshot contents
remain as recorded.
[IANA Nepal rules](https://data.iana.org/time-zones/tzdb-2026e/asia),
[IANA data scope](https://data.iana.org/time-zones/tzdb-2026e/theory.html).

Search covers Nepal. International locations require manual entry.
Settlement coordinates represent the named place. Use manual entry for
verified coordinates of the actual birth location. Nepali aliases depend on
source availability.

Offline verification passed 127 backend tests, 23 frontend tests, and two
mocked Playwright checks. The source distribution and wheels contained the
dataset and attribution, and search and timezone lookup passed from an
extracted wheel.

Live Playwright verification used the restricted development PostgreSQL role
at 1440 × 900 in English and 375 × 812 in Nepali. Keyboard and touch
selection, trusted coordinates and timezone, and AD and BS creation passed.
Equivalent profiles produced identical chart facts. A birthplace edit cleared
the displayed chart and preserved its historical snapshot. A label-only edit
preserved the saved location. Manual international entry, reopening and
calculating a saved profile, historical Nepal gap rejection, and international
DST overlap rejection passed. The browser reported zero uncaught JavaScript
errors, network failures, or horizontal overflow.

The three synthetic profiles were deleted and all four known snapshot URLs
returned HTTP 404. One synthetic development account and its audit history
remain. The browser verification did not independently query audit records.

### Unknown birth time

After BS normalization, the lunar mode uses the complete UTC preimage of the
saved local date. It enumerates the three UTC days that can overlap the date
on the integral-second grid used by IANA TZif. It merges consecutive matching
seconds into half-open intervals. This retains repeated clock times and dates
with disjoint UTC spans, and rejects skipped dates such as Apia 2011-12-30.
The model treats each UTC day as 86,400 seconds, consistent with Python
`datetime` and the existing chart pipeline. Lunar mode supports Gregorian
dates from 1801-01-01 through 2199-12-31, subject to ephemeris coverage.

The calculation evaluates the geocentric sidereal Moon with the existing Swiss
Ephemeris flags and selected ayanamsha. Each UTC span is divided into cells of
at most ten minutes. Each midpoint is surrounded by an angular radius equal to
half the cell duration multiplied by 30 degrees per day, plus 0.01 degree.
The 30 degrees per day is a conservative engineering bound for lunar motion
in this date range, informed by lunar orbital speed, distance, and inclination.
It is an assumption about the model inside each cell, not a measured maximum
from the sample grid. The 0.01 degree margin covers floating-point boundaries
and provides headroom over documented ephemeris discrepancies. It is not a
certified error bound. The samples and edge checks reject mixed ephemeris
sources, speeds exceeding the bound, or adjacent motion inconsistent with
the bound and margin. In those cases categories are unavailable.

Possible values are the union of all zodiac, nakshatra and pada bins
intersected by the enclosures, including across 0/360 degrees. A series is
stable only if this union has one bin. Otherwise the series is uncertain.
Conservative bounds can include neighboring bins that the true trajectory
does not reach, including at the exclusive end of the local date. The
interval boundaries are civil-time limits, not a birth time. An independent
offline fixture checks three tropical Moon samples against JPL Horizons DE441
before the application-specific sidereal convention is applied.
[NASA lunar orbital context](https://eclipse.gsfc.nasa.gov/SEhelp/moonorbit.html),
[Swiss Ephemeris accuracy](https://www.astro.com/swisseph/swisseph.htm),
[JPL Horizons](https://ssd.jpl.nasa.gov/horizons/).

`POST /api/v1/profiles/{profile_id}/chart` uses the saved certainty. The
known-time response retains its `chart` field and version 1 encrypted
snapshot document. Unknown time returns a `moon` field with the UTC spans,
duration, source, ayanamsha, method, and typed possible sets. It has no
ascendant, houses, natal fact IDs, or exact lunar position. It uses a domain
distinct `m_` fingerprint and an encrypted version 2 snapshot. The existing
ownership, profile revision, and idempotency checks apply. No schema migration
is required. Future interpretation consumers must handle this result as
interval evidence separately from the natal fact allowlist.

Offline verification passed 65 backend tests, 22 frontend tests, two mocked
Playwright checks, and three independent JPL longitude comparisons within
0.01 degree. Live verification used the restricted development PostgreSQL
role at 1440 × 900 in English and 375 × 812 in Nepali. It confirmed equivalent
AD and BS Moon results, idempotent version 2 persistence, cross-user 404s,
and profile revision tracking through both directions of a birth-time edit.
The version 1 compatibility check used a newly created synthetic natal
snapshot. The unknown-time views showed the limited result without an
ascendant, houses, an exact birth instant, or a natal chart. The browser
reported zero unexpected errors, network failures, or horizontal overflow.

The numerical guarantee is conditional on the motion bound and margin.
The enclosures give conservative possibilities. Unknown-time results are
ineligible for exact Dasha calculations. The three timing probes used
146–160 Swiss Ephemeris calls and observed about 6–135 ms for the locked
calculation. These observations do not guarantee latency. Concurrent
request performance remains unverified.

Both synthetic profiles were deleted, and all four associated snapshots
returned HTTP 404. The two synthetic accounts and their audit history remain.
The live verification did not independently query audit rows.

### Vimshottari Dasha

The backend module `app.calc.dasha` implements the `vimshottari-v1` method.
Vimshottari is a traditional Jyotish timing convention. Its periods do not
provide scientifically validated predictions of personal outcomes.

The 27 equal Nakshatras are indexed from Ashwini. Assign lords in the order
below and repeat it three times. In the classical Krittika-first enumeration
the same cycle starts at the Sun.

| Ashwini-first order | Ketu | Venus | Sun | Moon | Mars | Rahu | Jupiter | Saturn | Mercury |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Nominal years | 7 | 20 | 6 | 10 | 7 | 18 | 16 | 19 | 17 |

The initial elapsed fraction is the canonical sidereal Moon's distance
into the birth Nakshatra divided by its exact width of 360/27 degrees.
This is the equal-arc form of the traditional proportional balance. The
original Mahadasha start is the recorded UTC birth instant minus the
elapsed fraction times that lord's full duration. The balance at birth
is the complementary fraction times the same duration. At an exact
boundary the incoming lord starts with its full balance.

Each Antardasha lasts its lord's nominal years divided by 120 times the full
Mahadasha duration. Each Pratyantardasha uses that same rule with the full
Antardasha as its parent. Each subdivision begins with the parent's lord and
continues in cyclic order. This makes the subperiods active at birth
independent of how much of the opening Mahadasha remains. References are
the [Bṛhat Parāśara Horā Śāstra](https://vedic-astro.s3.amazonaws.com/books/bhrihat_parasara_hora_shastra.pdf),
chapter 46, verses 12–16 and chapter 51, verses 1–2, and
[P. V. R. Narasimha Rao, *Vedic Astrology: An Integrated Approach*](https://www.vedicastrologer.org/articles/vedic_astro_textbook.pdf),
chapter 16, sections 16.2–16.3.

The existing chart settings select a fixed year of 360.0 days (Savana),
365.2425 days (mean Gregorian calendar year), or 365.25 days (Julian year).
A day is exactly 86,400 seconds for this calculation. Years never advance
by calendar anniversaries. Leap seconds and alternate traditions that use
lunar transit times or other year constants are outside this method.

`calculate_vimshottari_from_chart` takes the natal `ChartFacts` Moon
placement, UTC instant and `year_days`, with birth-time certainty supplied
separately. It verifies the stored Nakshatra and Pada against the same
six-decimal sidereal longitude used by the natal calculation. No second
ephemeris calculation is performed. `calculate_vimshottari` also accepts
trusted longitude and an aware datetime directly. It uses the same
six-decimal quantization and normalizes 360 degrees to zero. A boundary
that falls between two representable longitudes uses the side of the
boundary indicated by the stored longitude. Exact birth time is eligible.
Approximate birth time produces an explicitly conditional result for the
entered time, with no uncertainty interval for its period dates.
Unknown-time inputs are ineligible even if their Moon-window Nakshatra is
stable.

Durations and offsets are exact rational microseconds until each boundary
is independently rounded to the nearest microsecond, ties to even, relative
to the same UTC birth instant. Each interval includes its start and excludes
its end. A parent and its children share the same rounded endpoints, and
consecutive periods share boundaries without gaps, overlaps or accumulated
rounding. This precision describes the schedule arithmetic. The underlying
longitude and recorded birth time constrain its accuracy.

The timeline contains exactly one 120-year cycle from the original opening
Mahadasha start, including its elapsed portion before birth. It has 9
Mahadashas, 81 Antardashas and 729 Pratyantardashas. `active_at(instant)`
looks up all three levels for an explicit aware instant and returns
`None` outside the cycle. `DashaPeriod.clip` returns a presentation window
that retains the original period and ID. The timeline ID derives from the
method version, UTC birth instant, canonical longitude, year length and
time certainty. Period IDs append the period's position at each level. IDs
are deterministic calculation identifiers and carry no authorization.

Offline reference tests use Rao's 360-day-year Example 50 lunar position.
They reproduce the Mars balance of 809.55 days to within 5.4432 seconds.
The difference comes from converting the book's 2°23′ Aquarius position to
six-decimal longitude. Subdividing the original Mars period places that
birth in Mars / Ketu / Jupiter. Rao's separate Venus example gives 1,200
days for Venus / Venus and 360 days for Venus / Sun, both reproduced
exactly using the same setting.

Final offline verification passed 96 focused tests, including all 27
Nakshatra mappings, all nine opening lords, all three year conventions,
and the public natal-chart regressions. Ruff lint and formatting, mypy,
and whitespace checks passed.

#### Dasha API and derived facts

`GET /api/v1/charts/{snapshot_id}/dasha` derives a schedule from the
encrypted version 1 natal snapshot. The existing snapshot reader checks
profile ownership before decryption. A missing or inaccessible snapshot
returns 404. A version 2 Moon-only snapshot returns HTTP 409 with
`DASHA_UNKNOWN_BIRTH_TIME`. The endpoint responds with
`Cache-Control: no-store`. The response identifies the original snapshot,
chart fingerprint, profile revision and whether that revision is current
at the time of the read. Historical snapshots retain their stored
certainty and calculation settings until the parent profile is deleted.

Optional `as_of` takes an ISO 8601 timestamp with an explicit UTC offset
and up to six fractional digits. Omission yields `not_requested`. A
prebirth instant yields `before_birth` even inside the opening Mahadasha.
At or beyond the cycle's exclusive end the result is `outside_cycle`.
Active periods are returned only for instants from birth through the
exclusive cycle end. Full original period boundaries are returned for
inspection in every successful response. JSON timestamps use UTC with
six fractional digits and a `+00:00` offset. Balances use reduced integer
numerator/denominator pairs.

The separate `facts` array contains a typed `initial_balance` and, when the
lookup is active, three typed `active_period` facts. Each carries its
snapshot scope, timeline identity, method version and birth-time certainty.
Active facts identify the exact evaluation instant and period. Fact IDs
include the snapshot and method scope. Active fact IDs include the UTC
evaluation instant. These facts are derived on demand, separate from
the immutable natal fact allowlist and the Moon-only response. They are
available for future grounding. There are no Dasha rows, migrations,
changes to encrypted snapshot content, or additional ephemeris calls.

An offline benchmark on the Windows development machine used 30 measured
iterations per supported year convention after five warmups. Across the
three medians, the engine took 7.54–8.00 ms. Engine plus response model
construction took 18.74–19.69 ms, followed by 5.56–5.67 ms for JSON
serialization. The full 819-period response with active facts was
168,714–168,719 bytes before compression. The benchmark excludes database,
decryption, HTTP and concurrent-request costs. Date lookups currently
return the full timeline with the updated active periods.

The workspace binds this timeline to the UUID in the chart calculation's
CORS-exposed `Location` header. The date field evaluates midnight UTC
on the selected Gregorian date. The current-time button sends an explicit
instant. The browser displays server timestamps and active periods without
performing boundary comparisons. Profile revisions and calculation setting
changes clear the previous timeline. A year-length-only change preserves
the displayed chart's original settings and requires recalculation before
Dasha can use the new year length.

Offline verification covered snapshot ownership, the Moon-only
eligibility error, historical revisions, deletion, deterministic facts,
all three year conventions, and lookups one microsecond before and
exactly at a transition. Mocked Chromium checks covered English desktop
and Nepali mobile, including retry, date selection, period drill-down,
stale responses, year-length changes and profile edits. The existing
chart API test verifies that CORS exposes the `Location` header.

Offline verification passed 108 backend tests, 17 frontend tests and
four mocked Chromium checks. Ruff, mypy, ESLint, TypeScript, the
production build and whitespace checks passed.

Live verification used the restricted development PostgreSQL role with
English Chromium at 1440 × 900 and Nepali Chromium at 375 × 812. It
confirmed browser access to the snapshot URL, all three year conventions,
microsecond transition boundaries, historical and conditional results,
the Moon-only 409 response, and cross-user 404s. There were no unexpected
console errors, request failures or page-level horizontal overflow.
Seven sequential responses measured 454–528 ms (482 ms median) and
166,338–168,741 bytes. Concurrent performance remains unmeasured.

Historical snapshots are available by UUID. The workspace has no history
picker. Both synthetic profiles were deleted and all five associated
Dasha URLs returned 404. Two synthetic development accounts and their
audit history remain. Audit rows were not independently queried.

### Supported calculation dates

Profile calculation uses the normalized Gregorian instant. It accepts dates where
the configured Swiss files or Moshier fallback cover all required placements.
Profile storage keeps its existing validation. Installed data and the selected
calculation settings determine actual coverage.

Astrodienst describes the analytic fallback as covering roughly 3000 BCE through
3000 CE. The bundled Swiss Ephemeris 2.10.03 code uses TT Julian Day limits of
625000.5 and 2818000.5 when deciding whether to fall back for the planets and
Moon. With an empty file directory, local native checks succeeded on
0001-01-01 and 3003-04-28 at 22:00 UTC, and returned a coverage error on
3003-04-29 at 00:00 UTC. These sample instants explain the boundary in the tested
configuration. The API follows native coverage at the normalized instant.
[Astrodienst coverage overview](https://www.astro.com/swisseph/swephinfo_e.htm)
[Swiss Ephemeris 2.10.03 bounds](https://github.com/aloistr/swisseph/blob/v2.10.03/sweph.h#L199-L202)
[Native fallback implementation](https://github.com/aloistr/swisseph/blob/v2.10.03/sweph.c#L1589-L1603)

A confirmed range failure returns HTTP 409 with `CHART_DATE_OUT_OF_RANGE`.
This includes native date-limit diagnostics and missing or out-of-range Swiss
data when the instant is also outside the native fallback interval. Unknown
native failures return the generic HTTP 500. The response and operational logs
omit native messages, ephemeris paths, and birth inputs.

### Sidereal transits and sign ingresses

`calculate_transit_positions(at)` returns geocentric sidereal longitude,
zero-based zodiac sign (Aries 0 through Pisces 11), speed in degrees per day,
and direct, retrograde or stationary motion for Sun, Moon, Mars, Mercury,
Jupiter, Venus, Saturn, Rahu and Ketu. It accepts an aware datetime, normalizes
it to UTC and uses the natal Gregorian UTC-to-Julian-Day conversion. Omitting
the instant samples the current UTC clock once. A snapshot records the
Julian Day (UT), ayanamsha, node type and aggregate and per-body ephemeris
sources. It uses the existing Swiss ephemeris flags, lock and Moshier fallback
policy. The defaults are Lahiri and mean nodes, with the same ayanamsha and
node options as the natal calculation.

Ketu is Rahu plus 180° modulo 360° and inherits Rahu's speed and source. Transit
ingress searches use the Rahu track for both nodes and shift the boundary by
180° for Ketu. This keeps the two event times identical even when adding 180°
to a longitude would round the result onto a sign boundary. Transit
motion uses measured speed, with `|speed| <= 0.00001°/day` classified as
stationary. This permits true-node direct motion while the natal fact's
traditional retrograde flag for both nodes retains its meaning. An exact
multiple of 30° belongs to the sign that starts at that longitude in a
snapshot. Ingress direction and destination describe which side the body
enters. The stationary classification threshold plays no role in crossing
detection.

`find_ingresses(body, start, end)` searches one supported body over a positive
interval of at most 366 days. It returns chronological events whose reported
UTC instants are in `[start, end)`. Each event carries the boundary longitude
(0° through 330°), the two sign indices, crossing direction and the calculation
conventions and source. Invalid times, settings and spans raise `ValueError`.
Native date coverage errors propagate as `EphemerisDateRangeError`. Other
native calculation failures or a change of ephemeris source within the sampled
track raise `CalculationError` and abort the search.

The search uses a fixed three-hour UTC grid. It splits cells at bracketed
speed reversals before looking for longitude crossings, so it can detect
direct and retrograde crossings of the same boundary within one cell.
Shortest signed angular differences handle 0°/360° wraparound. A sample
segment with a measured angular change of 30° or more raises a calculation
error. An exact contact must exit on the opposite side to count as a
crossing. Bisection of a bracket ends with adjacent UTC milliseconds and
reports the first tick at the boundary or on the entered side, at most 24
refinement iterations for a three-hour bracket. Millisecond resolution is a
numerical convention for reported times, and physical accuracy depends on the
ephemeris, Julian Day precision and local motion near the root.

The scan may sample up to three hours before the request and up to six hours
after it to keep brackets and exact-contact checks consistent across adjacent
windows. The padded dates must also be covered. The event ID includes a
version, body, ayanamsha, node type, boundary, direction and UTC Unix
millisecond. Timezone offsets and query bounds do not enter the ID. With the
same ephemeris and settings, partitioning a range assigns each locally
resolved crossing to exactly one adjacent window with the same ID. The
ephemeris source is reported separately. Source changes abort a search when
observed in its samples. The source flag does not fingerprint the underlying
files. Changed data or calculation conventions can change the computed
millisecond and ID.

The finite scan detects a single bracketed reversal per cell. Opposing
reversals within one cell that do not bracket a speed sign change, crossings
separated only below the time resolution, and very shallow excursions within
native numerical noise can escape detection. A contact still on the exact
boundary at the end of the scan remains unresolved. Local verification
includes synthetic edge cases and a minute scan of the installed Swiss Ephemeris.

A 366-day request has at most 2,932 grid samples. Each of the at most 2,931
cells can add 24 speed-refinement samples, one neighboring sample and up to
two longitude bisections of 24 samples each. The middle segment at a refined
reversal spans only one millisecond and needs no further refinement. This
gives a conservative ceiling of 216,895 native position evaluations per
body. Each position evaluation also makes one Julian Day conversion and
sets the sidereal mode. Ordinary searches refine only cells with candidate
crossings or reversals.

The local Swiss Ephemeris review sampled near-boundary cells every 15 minutes.
Over 10 years for the seven classical bodies and mean node, the largest
observed three-hour displacement was 1.923° for the Moon, and no sampled
cell contained multiple crossings. Over 100 years for the true node, one
near-boundary cell showed multiple speed reversals and no sampled crossing.
A one-year fallback probe found no sampled same-cell double crossings.
These probes cannot resolve excursions between samples or establish
completeness over all dates and conventions. No independent astronomical
reference was checked.

On the development workstation, serial 366-day searches for all nine bodies
used 31,643 native position evaluations in 7.05 seconds with mean nodes and
34,269 in 8.91 seconds with true nodes. Serial 30-day searches used 2,597
and 2,791 evaluations respectively and took about 0.6 seconds each. These
measurements describe the local 2026 search. Service latency under load
remains unmeasured.

Initial verification passed 176 affected tests. After the node correction,
the focused run passed 26 transit tests, including two new regression cases
and transit tests already covered by the initial run.

#### Read-only transit API

The three `GET` routes below require an active bearer account with the
existing chart-read permission. Their success and error responses use
`Cache-Control: no-store`. Unknown or repeated query parameters receive
`422`. Timestamps use ISO 8601 with an explicit offset and up to six
fractional digits. The service normalizes them to UTC.

| Route | Query and response |
| --- | --- |
| `/api/v1/transits/positions` | Optional `date` defaults to the request clock. Optional `ayanamsha` and `node_type` default to Lahiri and mean. The response includes `at_utc`, Julian Day (UT), engine version, effective settings, aggregate source and nine body positions with their own source, longitude in degrees and speed in degrees per day. |
| `/api/v1/transits/upcoming` | Optional inclusive `start` defaults to the request clock. Optional exclusive `end` defaults to 30 days after `start`. `planets` accepts case-insensitive comma-separated names and defaults to all nine bodies. Duplicate names are collapsed before charging the search budget. The response includes `evaluated_at`, the UTC bounds, effective settings, engine and ingress method versions, chronological `events`, and the sampled source for every selected body, including tracks without an event. |
| `/api/v1/charts/{snapshot_id}/transits` | Optional `date` works as in the positions route. Optional `ayanamsha` and `node_type` assert the effective conventions and a mismatch returns `409`. The response adds the snapshot context and Whole Sign house possibilities relative to Lagna and the natal Moon. |

Whole Sign houses are counted from an anchor's zero-based sign as house 1,
with wrap at Pisces to Aries. Each reference reports `established`,
`conditional` or `unavailable`. Exact natal snapshots supply a single
Lagna and natal Moon sign, with a separate flag for stored Lagna boundary
sensitivity. Approximate-time snapshots supply one conditional result for
each reference at the saved estimate. A Moon-only snapshot supplies an
established Moon-relative result for a stable sign, one conditional result
per possible Moon sign when ambiguous, or an unavailable result for missing
lunar evidence. Its Lagna result is always unavailable. The Moon-only
snapshot preserves ayanamsha and has no node convention. Its transit nodes
use mean, identified by `node_type_source: transit_default`. Known-time
overlays use both stored conventions.

Personalised reads use the existing owner-scoped snapshot integrity checks
and give the same `404 {"detail":"Item not found"}` for a foreign or missing
UUID. The service decrypts the authorised snapshot only. It ends the read
transaction before calling the transit engine, then rechecks snapshot
ownership, revision and account activity before returning facts. A parent
edit during calculation can make `is_current_profile_revision` false with
the stored result still available. A deletion observed at recheck yields
`404`, and an inactive account yields `401`. One metadata-only `SELECT`
checks both conditions and the revision against the same database view.
Under PostgreSQL `READ COMMITTED`, it sees changes committed before the
statement begins. Revocation after that point can race with response
delivery. The read acquires no row locks. The response excludes birth
details and profile fields. All results are computed facts, with transit
interpretation, standalone station events and alerts outside this API.

Ingress validation allows a positive UTC span up to 90 days and at most
270 body-days using the exact duration times the unique body count. Explicit
windows may be historical within ephemeris coverage. With the padded grid,
an accepted request has at most 2,196 grid samples and 2,187 cells across
all selected bodies. At most 73 additional samples per cell give a
conservative ceiling of 161,847 native position evaluations. Date coverage
errors, including padded dates, return `422`. Other calculation failures
return a generic `500` without a partial calendar.

Positions and overlays share a 30 requests per minute account limit.
Ingress searches allow six per minute per account. A limit rejection returns
`429` with `Retry-After` rounded up to whole seconds. The limiter removes
expired keys on traffic, at most once per minute, including accounts that
never request again. It retains counters for active windows per process.
Each process admits one transit calculation across all three routes using
a non-blocking permit before submitting to the dedicated worker. Otherwise
eligible requests that overlap active work return `503` with
`Retry-After: 1` after authentication and any snapshot read. The worker
future releases the permit on completion, including
failure. Request cancellation leaves admitted work running, and an ASGI
disconnect need not cancel the request. Neither case admits a second job
while native calculation is running. Database and auth work can still wait
for the framework's shared worker pool. Natal and other native calculations
can contend for the same Swiss Ephemeris lock (`SWE_LOCK`) without using the transit
permit. Admissions, rate budgets and native locking are per process, so
multiple workers multiply those budgets. Coverage and runtime depend on the
installed ephemeris.

Before the admission worker change, an offline Windows run measured
authenticated `TestClient` requests with in-memory SQLite and the installed
Swiss Ephemeris, after one warm-up per case. The fixed clock was January 1,
2026 at 12:00 UTC. Transit positions
had a median of 5.06 ms (12 requests) and the exact natal overlay had a
median of 6.97 ms (12 requests). The default nine-body, 30-day calendar took
602 ms at the median and used 2,621 track evaluations. A 90-day Moon,
Mercury and true Rahu calendar took 825 ms at the median and used 3,545
evaluations (five requests per calendar). These samples cover local request
handling and native calculation. Production throughput and tail latency
remain unmeasured.

Initial verification passed 864 offline tests and skipped 30 opt-in
PostgreSQL tests. After the authorization, rate-limit and admission changes,
25 focused tests passed. The focused run includes cases from the initial
suite along with new regression coverage.

#### 16.6 integration verification

Four focused cases passed against an isolated PostgreSQL 18 instance and
loopback Uvicorn using restricted database permissions. Closing a real HTTP
connection during an admitted Swiss Ephemeris search left the permit occupied.
Another request returned `503` with `Retry-After: 1`. After native work
finished, the endpoint returned `200` with nine positions. On a separate
PostgreSQL connection, committing a profile deletion before the final query
produced `404`. Committing account deactivation produced `401`. Both excluded
snapshot data. A foreign snapshot and a nonexistent snapshot returned the
same `404`. The test covers changes committed before the final query begins.
Revocations after that query can still race with response delivery.

With a controlled clock, the scheduler computed a Mercury retrograde station
and a Moon ingress. It delivered general and established personalised alerts,
excluded conditional evidence and pre-opt-in events, and waited until after
the station instant. After a simulated interruption during the second ingress
write, a fresh scheduler process resumed the stored checkpoint. Replaying the
pending window produced no duplicate notifications. The API verified pagination
and read-state changes. Profile revision, subscription withdrawal and profile
deletion cleared affected notifications. Deactivation made the inbox return
`401` and removed the account's remaining notification. The populated inbox
also passed real Chromium checks on English desktop and Nepali mobile,
including read-state persistence across reloads. These checks used generated
accounts, the actual frontend and API, and a disposable database.

Hosted verification used the restricted runtime role on the direct Neon
development endpoint with verified TLS and revision `0011_transit_scheduler`.
Authenticated requests returned nine positions, a bounded ingress calendar,
and owned exact, approximate and Moon-only overlays. The saved overlay became
historical after profile revision. Foreign and missing snapshots returned the
same `404`. The API accepted general and personalised ingress subscriptions,
both station directions, and changes to bodies and enabled state. English
desktop browser checks exercised positions, the ingress search and preferences.
Nepali mobile browser checks exercised the empty hosted inbox.

The bounded worker observed zero unrelated enabled subscriptions, acquired the
advisory lock and advanced the initially empty checkpoint over multiple jobs.
After shutdown, the completed checkpoint at `2026-12-06 05:40:53.045241 UTC`
remained unchanged for 35 seconds with no advisory lock. The worker process
was absent before and after that observation. No eligible notification was
observed during the hosted run. Delivery and restart recovery were verified
using the controlled clock on the disposable database described above.

A subsequent hosted profile revision retired the personalised subscription.
The remaining subscriptions were withdrawn, all three synthetic profiles were
deleted, and all four associated snapshot URLs returned `404`. The operator
verified both exact synthetic accounts were inactive, with deactivation audit
records and no remaining synthetic profiles, snapshots, subscriptions or
notifications. The checkpoint still matched the shutdown observation and no
lock was held. The operator reported two published sources, nine passages and
nine active display approvals before testing. The 16.6 pre-test digest artifact
could not be recovered, so exact before-and-after preservation could not be
established. The operator's read-only integrity check passed all eight phases
with the restricted runtime role, verified TLS and revision
`0011_transit_scheduler`. Both published source releases matched their reviewed
manifest, artifact and content digests. All nine exact passages, their hashes
and all nine active display approval bindings matched the reviewed 15.4C
publication manifests. The check found no current corpus integrity discrepancy.

Future hosted verification must persist the pre-test baseline in the private
verification location on D: and confirm that the comparison tool can read the
saved artifact before any hosted mutation begins.

Independent astronomical validation remains outstanding. Closely spaced
true-node reversals can escape the finite scan. API admission and rate limits
remain process-local. Scheduler catch-up uses a bounded lookback. Email and
external push delivery, production deployment and monitoring remain pending.

---

## 4. Tool Variance Analysis & Benchmark Findings

When Kundali outputs differ from third-party software (e.g. Hamro Patro, Jagannatha Hora, AstroSage), astronomical conventions account for observed differences.

### Third-Party Benchmark Audit (Hamro Patro)

Regression testing against Hamro Patro reference data revealed:
* **Planetary Longitudes (Sun, Moon, Mars, Mercury, Jupiter, Venus, Rahu, Ketu):** Constant offset of about 41 arcseconds under default Lahiri, about 11 arcseconds under LAHIRI_1940 with true node; remaining difference unexplained.
* **Saturn Discrepancy:** Engine matches direct library call; Hamro Patro's displayed value matches the engine's position three days later; cause unconfirmed. The discrepancy is explicitly documented in the private fixture (`known_discrepancy: true`) and asserted to exceed tolerance.
* **Lagna Discrepancy:** About 4 to 5 arcminutes, cause unconfirmed; engine matches stock Swiss Ephemeris. (Birth coordinates confirmed identical between tools, ruling out coordinate discrepancy).
* **External Checks:** Checked externally by the project author on 2026-10-10 (stock pyswisseph in Moshier mode; astropy's built-in ephemeris for Saturn); not reproduced by the repository's tests.

| Source of Variation | Typical Discrepancy | Architectural Resolution |
| :--- | :--- | :--- |
| **Ayanamsha Mode** | $\approx 30'' - 40''$ | Variations between historical Lahiri definitions (e.g. standard Lahiri vs Lahiri 1940). Supported via `ayanamsha: "lahiri" \| "lahiri_1940" \| "raman" \| "krishnamurti"`. |
| **Node Calculation** | Up to $1.5^\circ - 2.0^\circ$ | Mean nodes follow an averaged orbit; True nodes model instantaneous orbital wobble. Supported via `node_type: "mean" \| "true"`. |
| **Timezone Offset** | Hours / Sign shifts | Nepal Time (UTC+5:45) is non-standard. `timeconv.py` validates `Asia/Kathmandu` and rejects DST ambiguity. |
| **House Division** | House allocation changes | South Asian diamond charts use Whole Sign; Western and some Krishnamurti software use Placidus or Sripati. Default to Whole Sign. |
| **Ephemeris Engine** | Sub-arcsecond vs $\approx 1''$ | Sub-arcsecond accuracy requires Swiss Ephemeris `.se1` files; analytical approximations (Moshier) drift slightly over centuries. Provenance is tracked in metadata. |
