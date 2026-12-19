# Natal Yoga detection and Assistant boundary verification

Baseline `947a368` on main. This bounded authorization extends [§8.8](../Kundali_Project_Plan.md#88-yoga-detection) for two D1 combinations only. [Panchang Nitya Yoga](enhanced-calculation-specification.md) classifies the Sun–Moon longitude sum for a date and remains separate.

## Source decisions before implementation

| Rule | Selected formation test | Limits |
| --- | --- | --- |
| Gajakesari | [B. V. Raman, Three Hundred Important Combinations, no. 1, p. 13](https://studylib.net/doc/27411399/300-important-combinations-b.v.-raman) uses Jupiter in a kendra from the Moon. Count the Moon's sign as one and accept 1, 4, 7 or 10 per [Rao's definition of kendras](https://studylib.net/doc/27576134/basic-vedic-astrology-pvr-narsimha-rao). | Only the simple lunar definition. Rao's stricter Gaja-Kesari formulation and ascendant variants are outside this rule. |
| Budhaditya | [P. V. R. Narasimha Rao, Vedic Astrology: An Integrated Approach, §11.2.4, p. 114](https://studylib.net/doc/27576134/basic-vedic-astrology-pvr-narsimha-rao) explicitly defines formation by Sun and Mercury occupying one sign. | Raman no. 24 adds a 10° restriction in his remarks. We use Rao's sign test alone. Neither strength nor combustion is evaluated. |

These online transcriptions establish selected conventions, without establishing consensus, practitioner acceptance or predictive validity. No text or charts are imported. No cancellation, Raja Yoga families, interpretation, knowledge publication or Assistant tool is authorized here.

## Evidence contract

`natal-d1-v1` counts forward in zodiac order using saved sidereal placements. The two declarative records ship with the evaluator for this read-only milestone. The planned editable database catalogue and authoring workflow remain deferred to avoid migrations or changes to existing databases.

Use the stored six-decimal precision. At a sign edge either adjacent sign may have rounded to the saved value, including at zero. Evaluate all candidate pairs and withhold a mixed outcome. Retain a unanimous result. Approximate times describe only the entered instant, including negative results. Moon-only records cannot establish either pair. No house, Lagna, substitute instant or new ephemeris calculation is needed.

## Owned application surface

`GET /api/v1/charts/{snapshot_id}/yogas` uses the existing chart-read permission, owner-scoped decryption, integrity and revision checks, and no-store policy. It returns the original chart and snapshot IDs, engine, ayanamsha, ephemeris source and time certainty. Each result carries a rule ID, name, ordered planets, allowed positions, source, method, candidate positions and supporting fact IDs, longitudes and signs. Status is `detected`, `not_detected`, `ambiguous` or `unavailable`. Missing, duplicate or inconsistent required placements affect only their own rule.

In the User workspace, calculate a saved chart and open **Natal Yogas · D1** or **जन्मकुण्डलीका योग · D1** below the placements or Moon window. The disclosure loads on demand. Switching charts or leaving D1 discards its state. Approximate and unknown modes explain their limits before the results. The endpoint creates no snapshot fields, interpretation targets or chat context.

## Assistant boundary

The [Milan checkpoint](milan-qualification.md) recorded a pre-existing transitive import. Chat and conversation services reached `hosted_transport` through the shared semantic menu's Groq decoder. The menu now offers only a typed question, anchor and allowed labels to a selector. The isolated [study adapter](../../backend/app/ai/hosted_selector.py) owns model and prompt selection, provider serialization, pinned packet enforcement and envelope parsing. Only the study harness wires it in. Offline tests verify the original 13-packet digest and rejection paths. No hosted request was sent.

The contract adds the interactive and tool chat services as roots and forbids the new adapter. All previous exclusions remain. Both Assistant test modules now declare fixture types and check optional evidence before accessing it. Their baseline typing errors surfaced when checking the study harness. The deliberately invalid historical citation remains a rejection test.

## Verification and limits

- 641 selected backend tests passed, including the chart API, natal Yogas, Milan, Ashtakoota, Panchang, Dasha, divisional charts, dignity, Moon windows, grounding and Assistant regressions. The run deselected 2,049 other tests.
- The [independent sign oracle](../../backend/tests/unit/test_natal_yogas.py) partitions signs by modality for Gajakesari and compares sign indices directly for Budhaditya across all 144 ordered pairs. With the Sun at 1°, Mercury at 29.999999° qualifies, 30° is ambiguous, and 30.000001° fails. A saved Jupiter at 60° relative to a 350° Moon admits positions 3 and 4. These are synthetic rule checks, without independent astronomical certification.
- [HTTP tests](../../backend/tests/integration/test_charts_api.py) cover all three time modes with in-memory synthetic SQLite, ownership denial, unauthenticated requests, deterministic replay, unchanged saved data and a guard against recalculation.
- Ruff lint and formatting plus mypy passed for all 12 changed Python files. Import-linter kept all five contracts. ESLint passed for the changed frontend files. The Next.js production build including TypeScript passed.
- The [connected Chromium test](../../frontend/e2e/natal-yogas-connected.test.mjs) passed on the refreshed loopback `-Prototype` with the existing synthetic fixture. It exercised English and Nepali keyboard disclosure, API status, no-store, rule sources, fact references, method and panel fit at 1440, 1280, 820, 768, 640, 390 and 320 CSS pixels. No page exceptions occurred. Browser coverage is limited to the timed fixture and one engine. No independent language or screen-reader review is claimed.
- No existing database was migrated or replaced. The approved synthetic exception covered test persistence and local session use only. Artifacts stayed under `D:/DevCache/Kundali/natal-yoga`. No change to Milan scoring, practitioner review, table clearance or deployment gates. V2.1K.2 remains pending human approval.
