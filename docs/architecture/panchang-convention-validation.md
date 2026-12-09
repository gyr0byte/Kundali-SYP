# Milestone 20.3 · Nepal Panchang convention and solver validation

**Research decision · 2026-12-09.** Recommend `visible-upper-limb-flat-v1` as the single candidate to take to operator and Nepal Panchang practitioner review. The dated comparisons generally favor it over the centre/no-refraction model. Published daily references still lack the combination of authoritative Nepal calculation settings and matched horizon metadata needed for approval. Production work remains gated. [20.3A Panchang proposal](enhanced-calculation-specification.md#panchang)

## Horizon and Nepal references

For both local probes use `Asia/Kathmandu` (+05:45 on these dates), sea-level model altitude, a flat 0° horizon and no terrain. Kathmandu is sampled at 27.7172°N, 85.3240°E. This is a city reference point. Pura Khabar supplies the Itahari coordinates 26°40′N, 87°16′E and identifies its angular calculation as Surya Siddhanta using Nepal national time. It gives no altitude, horizon or refraction metadata and no exact coordinate for its Kathmandu entry. Nepali Patro's dated cards give minute values without sufficiently specified site coordinates, horizon or angular engine settings. [Pura Khabar, 2082 Bhadra 22](https://purakhabar.com/archives/40207) · [Nepali Patro, 2082 Ashoj 6](https://nepalipatro.com.np/calendar/bs/2082-06-06/panchanga) · [Nepali Patro, 2082 Poush 25](https://nepalipatro.com.np/calendar/bs/2082-09-25)

| Date and comparison location | Published rise / set (NPT) | Swiss visible (NPT) | Swiss Hindu centre (NPT) |
| --- | --- | --- | --- |
| 2025-09-07 Kathmandu, Pura Khabar | 05:45 / 18:17 | 05:45:18 / 18:17:43 | 05:49:03 / 18:13:59 |
| 2025-09-07 Itahari, Pura Khabar | 05:37 / 18:09 | 05:38:08 / 18:09:22 | 05:41:50 / 18:05:40 |
| 2025-09-22 Kathmandu city probe, Nepali Patro | 05:52 / 17:59 | 05:52:10 / 18:00:15 | 05:55:53 / 17:56:32 |
| 2026-01-09 Kathmandu city probe, Nepali Patro | 06:58 / 17:24 | 06:55:49 / 17:25:44 | 06:59:56 / 17:21:37 |

As an additional winter diagnostic, Udyog Jyotish publishes 06:56 and 17:25:29 at 27.7017°N, 85.3206°E with a calibrated Lahiri label. Its exact horizon parameters and independence from Swiss Ephemeris are unverified. The spread in the January comparisons justifies documenting the location and model assumptions on a validated fixture. The official Nepal committee's 2083 publication notice requires *Ketakiya Graha Ganita*. Its almanac listing was located, but matched daily rows with full model and horizon metadata were unavailable for this comparison. Do not imply the proposed Swiss calculation reproduces official Nepal Panchang. [Udyog Jyotish, 2026-01-09](https://udyogjyotish.com/en/panchang/kathmandu/2026-01-09) · [Nepal committee notice](https://npns.gov.np/content/10/panchanga-publication-20830602/) · [Official almanac listing](https://www.npns.gov.np/pages/panchanga-of-the-year-2083-5/)

The horizon choice cannot resolve conjunction or other angular differences. On 2025-09-07, Swiss Lahiri at the full-moon Tithi boundary gave 23:53:54 local, USNO gives 23:54 local at published minute precision, and Pura Khabar gives 23:49. Pura Khabar reports the Shatabhisha boundary at 22:55 and calendar Yoga at 11:11. The matching Swiss Lahiri boundaries are 21:56:31 and 09:37:38. On 2026-01-09, Nepali Patro reports Tithi/Nakshatra/Yoga boundaries at 10:40/17:22/20:46, while Swiss Lahiri gives 07:20:54/13:55:56/17:10:41. Treat these as comparisons across models. Track absolute UTC roots, ayanamsha, model, offset and day attribution separately from each horizon event. [USNO phase table](https://aa.usno.navy.mil/calculated/moon/phases?date=2025-08-19&format=p&nump=50&submit=Get+Data) · [Itahari daily source](https://purakhabar.com/archives/40207) · [Winter daily source](https://nepalipatro.com.np/calendar/bs/2082-09-25)

### Model proposed for approval

Pin standard visible upper-limb refraction, flat 0° horizon, model observer height 0 m, pressure 0 hPa as the Swiss automatic-standard-pressure sentinel, temperature 15°C, and topocentric solar geometry. With native `swe_rise_trans`, use `SEFLG_SWIEPH`, `SE_CALC_RISE` or `SE_CALC_SET`, and no additional rise-mode bits. Use the request coordinates and half-open IANA civil spans. Keep `SE_BIT_HINDU_RISING` (centre, no refraction, geocentric with ecliptic latitude ignored) as the research comparator. The calculated event is defined by the stated model and can differ from observed local sunrise. Require sign-off on this model, a named Nepal reference edition, and its timing tolerances before adopting it. A source match needs published or independently confirmed coordinates, timezone, altitude, horizon, limb/refraction, ephemeris/ayanamsha and rounding. Compare several seasons, a second location and a near-sunrise change where the two models lead to different Vara or limb attribution. [Swiss rise/set documentation](https://www.astro.com/swisseph/swephprg.pdf) · [USNO horizon definition](https://aa.usno.navy.mil/faq/RST_defs)

## Effective ephemeris coverage and continuous rates

Local `swisseph-ffi 1.0.0` loaded native Swiss `2.10.03`. `swe_get_current_file_data` returned DE441 for both files. Metadata values are ephemeris time, with the following actual results from the installed files. File digests and the probe script are retained on D:. [Swiss file format and naming](https://www.astro.com/swisseph-download/doc/swisseph.pdf) · [Tagged Swiss source](https://github.com/aloistr/swisseph/tree/v2.10.03)

| Native file slot | Data file | Header JD interval |
| --- | --- | --- |
| Planetary source | `sepl_18.se1` | `2378496.5` to `2597651.3591467496` |
| Lunar source | `semo_18.se1` | `2378487.555370702` to `2597656.4574524714` |

Effective `swe_calc_ut` coverage differs from those header endpoints. At 1800-01-01 00:00 UTC the Sun fell back to Moshier while the Moon remained Swiss. Both were Swiss at 1800-01-03 00:00 UTC. At the far edge, both were Swiss at 2400-01-08 20:37 UTC and both had already fallen back on 2400-01-10 shortly before the nominal planetary end expressed as a UTC JD. Those are probes, with no assertion of the exact fallback instant. Require both effective flags and qualified coverage for the whole evaluation and look-ahead interval, including rise/set status and source checks. The 1801–2198 candidate bounds retain a substantial margin. [Swiss calculation and source flags](https://www.astro.com/swisseph/swephprg.pdf)

At each of **290,747** 12-hour UTC samples from 1800-12-29 through 2199-01-04, both bodies returned Swiss provenance. Native apparent sidereal `SEFLG_SPEED` diagnostics gave these sampled extrema in degrees/day.

| Track | Minimum | Maximum |
| --- | ---: | ---: |
| Moon longitude `M` | 11.76022 | 15.39364 |
| Elongation `M-S` | 10.74091 | 14.39280 |
| Calendar Yoga `M+S` | 12.72279 | 16.41127 |

The samples challenge the proposed 6–24°/day enclosure and give no continuous proof. In particular, certify the derivative with respect to the UTC-derived input even if native speeds are obtained from the ephemeris-time computation. The solver needs continuity, a positive lower derivative bound, a finite upper bound and an angular evaluation error. A fallback, segment seam or discontinuous approximation can invalidate simple endpoint enumeration.

### Solver qualification plan

1. Pin the exact wrapper, native library, ephemeris bytes, Lahiri mode, flag set, timezone data and UT/TT handling. Reject file substitutions by validating digests or qualifying the new source. Reconcile the installed binary with the reference source before relying on implementation-level bounds. [Tagged native source](https://github.com/aloistr/swisseph/blob/v2.10.03/sweph.c)
2. Decode the planetary, Earth and Moon Chebyshev segments used by the pinned build. In `sweph.c`, follow `get_new_segment`, `rot_back`, `swe_calc_ut`, `app_pos_etc_sun` and `app_pos_etc_moon`. Bound values and derivatives on each segment from coefficients using outward-rounded interval arithmetic and subdivision (e.g. interval Clenshaw or a Bernstein enclosure). Include the normalization `2 / dseg` used in `swi_edcheb`. Propagate through light-time evaluations, apparent-position and ecliptic transformations, Lahiri offset, UT→TT and the conversion to each angular derivative. Assert a positive lower bound on the XY projection denominator when converting a Cartesian direction to longitude. Check shared segment endpoints, joins in time/rotation models and directed angular continuity. [Ephemeris evaluation](https://github.com/aloistr/swisseph/blob/v2.10.03/sweph.c) · [Chebyshev routines](https://github.com/aloistr/swisseph/blob/v2.10.03/swephlib.c)
3. Combine certified common-domain enclosures for `M`, `M-S` and `M+S`. Establish the numerical error allowance separately for evaluated angles and dates, including knot discrepancies, floating-point rounding and UT approximation. Accept a range only when continuity and monotonicity or per-interval event counts are established throughout with sufficient margins. Use locally certified subdivision or narrow the advertised range when a global envelope fails. Mark incomplete spans unavailable when the time, error or work budget is exhausted.
4. With certified bounds, choose an unwrap step with maximum travel strictly below 180°. Enumerate every crossed bin boundary, then refine against an angular error interval with bracket width at most 0.25 seconds where provable. An interval overlapping civil midnight or sunrise needs refined attribution or explicit uncertainty. The bracket width measures numerical search precision. Compare model agreement separately in UTC.
5. Verify wrapped 0°, simultaneous Tithi/Karana roots, multiple transitions, repeated and skipped sunrise labels, a crossing near midnight and one near sunrise, both UTC edges, skipped and repeated IANA dates, high-latitude missing sunrises, and forced fallback and budget exhaustion. Require identical results across interleaved ayanamsha calls. Run an independent astronomy check with matched settings and a separately signed Nepal practitioner review for day attribution. Retain reproducible evidence without private charts.

Raw values, including additional diagnostic dates, are in `D:\DevCache\Kundali\20-3-milan\panchang-probes.txt`. Horizon acceptance and rate certification both remain open.
