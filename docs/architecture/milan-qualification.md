# Kundali Milan engineering and qualification checkpoint

19 December 2026 · Baseline `origin/main` at `8cfd477`

**Engineering complete for the controlled local academic scope. Unrestricted release remains blocked.** The [project plan §8.7](../Kundali_Project_Plan.md#87-kundali-milan-ashtakoota) calls for a deterministic comparison between two profiles, a rule for each score and a total out of 36. Explicit profile and immutable snapshot IDs bind each role. The API supplies a versioned method, source pin and per-component rule IDs. English and Nepali explanations are local. No AI, predictions, cancellation rules, Manglik Dosha or Rajju enter the calculation.

## Scoring evidence

The [methodology decision](ashtakoota-maitreya-methodology.md) remains `ashtakoota-maitreya8-eight-v1` at `dc468ded92798638f36a318838fc34eaf8623640`. The three archived C++ files matched their SHA-256 receipts. Extraction from Partner.cpp and Nakshatra.cpp reproduced all 230 ordered cells and both star assignments. The upstream aggregate includes Rajju, so the comparison uses only the agreed eight components. The engine, arrays and geometry retain their scoring conventions.

| Koota | Maximum | Engineering check |
| --- | ---: | --- |
| Varna | 1 | Groom rank at least bride rank over 144 ordered sign pairs |
| Vashya | 2 | 25 cells, groom row first. Exact 255° and 285° enter the second half. Saved envelopes spanning those points can leave the score ambiguous. |
| Tara | 3 | 729 ordered star pairs, zero-based steps both ways, residues 3, 5 and 7 excluded |
| Yoni | 4 | 196 cells and 784 directed lookups. Only Yoni uses the 28-star Abhijit geometry. |
| Graha Maitri | 5 | 49 directed ruler relationships and combined scores over all 144 sign pairs |
| Gana | 6 | Nine directed cells and 729 ordered standard-star lookups |
| Bhakoot | 7 | All 144 sign pairs and the six accepted modular separations |
| Nadi | 8 | All 729 star pairs including zero for a shared group |

The [native regression suite](../../backend/tests/unit/test_ashtakoota_maitreya_data.py) covers the existing review cases A through H in both directions. This is shared-source engineering evidence. A synthetic 59° bride and 53° groom scored all eight maxima, 72 integer half-points. Reversal gave 70. The approximate input kept both totals conditional. The browser pair at 164° and 20° scored 21.5 and 17.5 on reversal. Replay matched exactly.

## Evidence and uncertainty

Both producers use geocentric Swiss sidereal Moon positions. The 0.2.0 to 0.2.1 change in `619621e` corrected the saved Pada label. Milan reconstructs from the six-decimal longitude in either version. The [cross-check](../../backend/tests/unit/test_milan_eligibility.py) compared 100 timed envelopes with full v2 windows across four ayanamshas, five civil dates and five instants per date, including Nepal's 1986 offset change and US short and long days. All feasible timed classes were contained. This is a sampled compatibility check using the same ephemeris. It cannot establish independent astronomical accuracy.

The [eligibility contract](milan-eligibility-contract.md) still requires current distinct selections, matching ayanamsha, verified Swiss provenance and consistent joint Pada evidence. Timed and window inputs can now occupy either role. No representative birth time is inferred. HTTP tests exercise every exact, approximate and unknown pairing. The 5 January 2000 UTC window against 20° gave 20 and 19 points in the two directions despite multiple feasible Yoni stars. The 1 January window against that angle withheld varying scores. Known zeroes survive. Any unavailable component suppresses the total.

At 280.5° and 281° against 270°, Yoni changes from four to two points. A stored 280.888889° or the whole first Shravana Pada admits both. The native lookup can reach index 28 just below 360°. A zero-degree saved envelope includes that seam. The workspace explains why Yoni and the total are unavailable. No clamping, substitution or change to D1 was made.

## Verification and operating limits

- 135 focused pytest cases passed across Milan, Ashtakoota, Moon windows and dignity. Ruff and focused mypy passed. ESLint on changed source and browser tests and the Next.js production build including TypeScript passed.
- Both calculation import contracts passed. The full import-linter run remains red on the existing Assistant hosted-adapter contract. A clean export of `8cfd477` produced the same forbidden source and destination pairs. All application import statements matched the baseline by syntax tree. This separate issue is outside Milan and remains unchanged.
- The [HTTP suite](../../backend/tests/unit/test_milan_service.py) exercised encrypted synthetic snapshots, unauthorized and forbidden requests, opaque association failures before decryption, integrity errors, both revision races, account and snapshot loss, no-store responses and production and remote denial.
- The [browser suite](../../frontend/e2e/milan-workspace-browser.test.mjs) passed in Chromium and WebKit, including keyboard use, automated accessibility checks, 320 px Nepali reflow, decimal integrity, contradictory totals and delayed selection and account changes. The first concurrent Chromium run timed out. Isolated reruns passed.
- The production frontend at `/user/milan` reached the loopback FastAPI route in English and Nepali Chromium and Nepali WebKit. The test used a synthetic session, simulated persistence and profile/history responses, real encrypted snapshot verification and real scoring. The initial older harness lacked a session family and received 401. Updating its synthetic session restored the current authentication contract. No production auth change was made. Each run checked eight explanations, reversal, replay, mixed windows, wrap suppression and a stale 409 that cleared both selections and disabled resubmission.
- Verification files are on D: under `DevCache/Kundali/milan-qualification` and pinned receipts under `DevCache/Kundali/20-3-milan`. The [earlier connected acceptance](unified-acceptance.md) documents the database-backed baseline. This run used no database exception. The existing prototype listeners on 3201 and 8426 were left running. The already-running backend needs a normal authorized restart to load the new API. No live database-backed rerun or independent language review is claimed. Hosted inference stayed off. Assistant code and pending V2.1K.2 decisions were untouched.

## External decisions before unrestricted use

1. Obtain a dated independent practitioner response using the [existing case sheet](milan-practitioner-review.md) alone. Require references, all ordered component scores, uncertainty and near-wrap decisions, and explicit acceptance, conditions or refusal. Compare with the internal key only after return. Include Nepali terminology in review.
2. Resolve table authorship, source edition, third-party permissions and reuse clearance for matrices and star assignments. The [source adjudication](ashtakoota-source-adjudication.md) and [draft inquiry](maitreya-table-rights-inquiry.md) remain available. The recorded GPLv3 election and retained notices cover the existing incorporation decision. No separate table clearance was received or inferred.
3. Obtain operator authorization for any wider deployment after those decisions and the [academic release requirements](academic-release.md). Default and production serving remain disabled.
