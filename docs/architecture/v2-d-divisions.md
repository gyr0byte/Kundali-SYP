# V2-D · Additional divisional charts

Baseline `6f401f7` on main. The workspace offers D1 Natal, D2 Hora, D3 Drekkana, D7 Saptamsa, D9 Navamsa, D10 Dashamsa and D12 Dwadashamsa. D1 remains the basis for Yoga, Manglik and Assistant context. The [existing D9 and D10 rules](divisional-charts.md) keep their versions.

## Sources and conventions

The verse numbers below follow the [English BPHS.HTM print edition of Brihat Parashara Hora Shastra](https://lakshminarayanlenasia.com/articles/BPHS.pdf#page=16), dated 5/6/2008 in its footer, chapter 6, printed pages 16–17. The copy does not establish a critical edition. Chapter 7, opening varga applications, informs the brief traditional subject labels. These labels make no personal predictions.

Use Aries as index zero, natal sign s and zero-based part k. Reduce all outputs modulo 12. Odd signs in the text have even indices. Count forward inclusively unless the table gives an explicit pair.

| Method | BPHS | Width | Sign |
| --- | --- | --- | --- |
| D2 Hora `parashara-d2-v1` | 6.5–6 | 15° | Odd signs give Leo then Cancer, even signs Cancer then Leo |
| D3 Drekkana `parashara-d3-v1` | 6.7–8 | 10° | s + 4k, the first, fifth and ninth from s |
| D7 Saptamsa `parashara-d7-v1` | 6.10–11 | 30°/7 | Odd signs start at s, even at s + 6. Advance k signs in both cases |
| D12 Dwadashamsa `parashara-d12-v1` | 6.15 | 2°30′ | s + k for either parity |

BPHS specifies solar and lunar rulership. The explicit two-sign display follows [Raj Kumar, Vargas — A Vedic Approach, printed p. 14, Hora](https://storage.yandexcloud.net/j108/library/is4k9gef/Raj_Kumar_-_Vargas_-_A_Vedic_Approach.pdf#page=17). [Shiv Kumar Chada's Hora discussion](https://www.bhaktivedantacollege.org/bvc_site/resources_services/articles/pdfs/jyotish/formal/english/shiv_kumar_chada.pdf) describes this practice and disputes its exclusivity. A cyclic twelve-sign Hora or a continuous Aries-first sequence of 36 thirds would produce different charts. D3 uses the explicit trinal assignment in 6.7–8. D7 reverses the starting relationship for even signs, with no reversal of zodiacal traversal. Other schemes would require separate method IDs and review.

## Evidence and access

The owner-scoped snapshot division endpoint is the access boundary for each method. Future entitlements can be evaluated there after ownership checks. No subscription state, paid access, new storage or AI call is required. The selector requests one division at a time. A report checks all six against the same current snapshot and revision.

For factor n, floor the within-sign longitude times n / 30 using rational arithmetic. Bins include the lower edge and exclude the upper edge. 360° wraps to Aries. Enclose each saved six-decimal longitude within ±0.000000500001°. Return all distinct mapped signs touched, including across zero. Assign a sign only for a singleton. Both nodes use their own saved longitudes after natal axis validation. D2 can put both in one sign. Whole Sign house equals 1 + (body sign − divisional Lagna modulo 12). Missing geometry or unsupported precision withholds that position. Ambiguous Lagna withholds houses.

Approximate placements are conditional at the supplied time. Unknown time yields only Moon evidence. Check civil spans, duration, source and consistency of saved signs, Nakshatras and Padas. Project every full possible 3°20′ Pada and union the results. This conservative enclosure can overstate possibilities. D10 and D12 cannot resolve a whole Pada to one sign. No representative time, degree or house is inferred.

## Verification

- 118 focused backend tests passed across divisional arithmetic, facts, chart service and chart API. Independent sign rows cover 288 new bins, exact edges and both sides, rounded inputs, wrap and 108 lunar intervals per method. Fixtures cover Lagna and nine bodies, houses, all time modes, missing and inconsistent evidence, ownership and historical revisions.
- Ruff, focused mypy, five import contracts, TypeScript, focused ESLint and 38 frontend tests passed.
- Connected Chromium on the isolated loopback academic Prototype exercised both languages and both Indian layouts at 1440, 390 and 320 pixels. Four delayed switches retained D9 after leaving the requested chart. A second account received 404 for all four new divisions.
- Synthetic downloads in each language produced eight timed pages and four Moon-window pages. Poppler rendered the PDFs. Timed pages 3–5 pair D2/D3, D7/D12 and D9/D10. Moon-window tables disclose possible signs. Screenshots and PDF samples stay outside Git in `D:/DevCache/Kundali/v2d/output`.
- The admin inventory counted 26 serving sources and 332 active and eligible revisions. This count does not establish per-revision hash parity. No migration or knowledge publication occurred.

The supervised Nepal academic restrictions remain. PDF pages remain rasterized. Browser coverage was Chromium only. Independent bilingual, practitioner, accessibility and redistribution reviews remain open. V2-E was not started.
