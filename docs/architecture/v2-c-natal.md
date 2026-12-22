# V2-C · Natal Yogas and Manglik placement

Baseline `5864d81` on main, 22 December 2026. Open **Natal Yogas · D1** below a saved User chart for the eight results and the separate Mars check. Compare two current charts in **Kundali Milan** for one Mars check per role. Both downloads include these findings. Panchang Nitya Yoga still uses the Sun–Moon longitude sum for a date.

## Selected rules

The [original two conventions](natal-yoga.md) retain `natal-d1-v1`. The six additions use `natal-d1-v2`. Section references below are to [P. V. R. Narasimha Rao, Vedic Astrology: An Integrated Approach](https://www.vedicastrologer.org/articles/vedic_astro_textbook.pdf), first published in 2000, author PDF with the March 2010 update, printed pp. 114–118.

| Identifier | Formation in the saved sidereal D1 | Locator |
| --- | --- | --- |
| gajakesari | Jupiter in positions 1, 4, 7 or 10 from the Moon | Raman, Three Hundred Important Combinations, no. 1, p. 13 |
| budhaditya | Sun and Mercury in one sign | §11.2.4 |
| ruchaka | Angular Mars in Aries, Scorpio or Capricorn | §11.4.1 |
| bhadra | Angular Mercury in Gemini or Virgo | §11.4.2 |
| hamsa | Angular Jupiter in Sagittarius, Pisces or Cancer | §11.4.5 |
| malavya | Angular Venus in Taurus, Libra or Pisces | §11.4.4 |
| shasha | Angular Saturn in Capricorn, Aquarius or Libra | §11.4.3, Sasa |
| chandra_mangala | Moon and Mars in one sign | §11.3.5 |

Angular means whole-sign house 1, 4, 7 or 10 from Lagna alone. The sign sets combine own and exaltation signs. [Mantreswara, Phaladeepika, G. S. Kapoor translation and annotations, chapter 6, verse 1](https://www.panchanga.lv/wp-content/uploads/2020/06/Phaladipika_Shri-Mantreswara.pdf#page=55) corroborates the five combinations. The commentary records a strength-qualified reading. We follow Rao's explicit geometry without ranking planets, adding lunar quadrants or evaluating strength. Chandra-Mangala requires actual sign sharing, excluding aspect-only readings. No degree orb, combustion, cancellation, Raja Yoga or personal effects are inferred.

## Mars placement outside the score

`manglik-lagna-v1` evaluates only the house list in the Kerala verse reported by [B. V. Raman, Muhurtha, “The So-called Kuja Dosha”](https://ved.bz/_jyotish/books/muhurtha.html) in the online transcription, print edition unconfirmed. Mars must occupy **2, 4, 7, 8 or 12** from Lagna. This is a reproducible subset of Raman's discussion. His wider treatment also counts from the Moon and Venus and discusses exceptions. [PanchangTime's modern six-house convention](https://panchangtime.com/about/mangal-dosha) includes house 1 too. For example, Mars rising falls outside this check even though the latter convention includes it. Using the attested five-house list and a single verifiable house origin avoids combining divergent conventions. No universal classical attribution is assumed.

A match concerns the placement alone. There is no combined status, exception test, inferred cancellation, relationship recommendation, harm prediction or scientific compatibility claim. [Maitreya8](ashtakoota-maitreya-methodology.md) retains its ordered eight components and 36 points. Independent practitioner assessment, table rights, bilingual review and academic release restrictions remain open.

## Evidence and access

[The existing evaluator](../../backend/app/calc/yogas.py) reads the immutable snapshot. It requires unique body and fact IDs, six-decimal longitude in [0, 360), consistent sign index and name, and a matching stored whole-sign house for Lagna rules. The reference sign counts as one. For zero-based signs a and b, position is `(b - a) mod 12 + 1`. Exact multiples of 30° admit the previous and current signs, including Pisces at 0°. Evaluate each pair jointly before combining outcomes. Mixed outcomes are ambiguous, uniform outcomes detected or not detected. Candidate signs and positions remain visible. Missing or inconsistent required evidence is unavailable. Approximate times describe the submitted instant only, without a stability interval. A civil Moon window supplies no timed D1 and all nine checks are unavailable.

The owner-only chart derivation returns a separate `manglik` field. These versioned rule groups and the service boundary allow future access checks without embedding commercial logic in the engine. The client checks the snapshot IDs and reads the supplements before the existing live pair authorization and revision recheck. A failed supplemental read can block the combined view. The score API remains independent. Downloads revalidate the selection before release. No new interpretation, knowledge publication, billing or hosted inference was added.

## Verification

- 161 focused pytest cases passed across natal formations, charts, readings, Milan and Ashtakoota. Named-sign fixtures exercise all 144 sign pairs for each angular test, all twelve Mars houses, sign seams, contradictory evidence, missing Lagna and time certainty. The API suites exercise other owners and stale selections.
- Ruff, mypy over 251 application files and five import contracts passed. TypeScript, focused ESLint and nine Node tests passed. The isolated Chromium Milan test passed with mixed approximate and unknown times, role reversal, delayed responses, account changes, accessibility checks and PDF replay. The connected natal browser test passed in both languages.
- Connected loopback Chromium used synthetic accounts. The other account received private 404 responses for chart, formation, reading and comparison requests. Both languages passed Yoga reflow at 1440, 1280, 820, 768, 640, 390 and 320 px. The Milan supplement fit at 1440, 1280, 820, 768, 390 and 320 px.
- English and Nepali timed PDFs had six Kundali pages and three Milan pages. The English unknown-time download had three pages. Visual checks sampled rendered formation and supplement pages. The V2-A image-based PDF accessibility limitation remains.
- Local evidence lives under `D:/DevCache/Kundali/v2c`, including screenshots in `output`, samples in `output/pdf` and test logs. The read-only inventory counted 26 serving sources, 332 active approvals and 332 eligible revisions. This count does not verify individual hashes. No migration, corpus mutation or public release was performed. The synthetic Prototype remains available on loopback.
