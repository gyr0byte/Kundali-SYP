# Phase 7.5A · Assistant release assessment

[Phase 7 closure](assistant-phase7-closure.md) records the connected regression, context correction, original requirements and deployment gaps.

14 December 2026 · Starting revision `3dcda707bf9dd11097be0e58e595e2c1c29550ef`

**Keep the deterministic Assistant. Do not enable ordinary model routing or free-form automatic serving.** No additional live comparison is justified now. The candidate can enforce a recognized request, but cannot independently establish what an unfamiliar one means. No independent evidence establishes bilingual generated quality. A repeat generation run would leave both gaps open.

## Decision by capability

| Capability | Highest supported assessment | Remaining limit |
|---|---|---|
| A. Deterministic Assistant | [Connected-qualified](assistant-connected-qualification.md) in the earlier controlled setting | These routing changes have offline coverage only. No new connected or deployment claim. |
| B. Model-assisted understanding | Implemented and live-tested on selected synthetic cases | Unqualified for general questions. The live server knew the developer key. |
| C. Native selection | Implemented, offline and connected exercise, live-tested | Unqualified for release. Keep as an experimental comparator. |
| D. Structured intent | Offline-qualified for the cases below | No provider compatibility, model accuracy or connected result. |
| E. Grounded generation | Implemented, live-tested, unqualified | Across the four reported studies, 0 automatic releases in 59 attempts. |
| F. Semantic validation | Offline-qualified for narrow, digest-specific positives and negatives | General entailment, multilingual coverage and true rejection rates remain unknown. |
| G. Independent bilingual assessment | Unqualified | Practitioner, native Nepali and reader judgments are separately pending. |
| H. [Original SYP](../Kundali_Project_Plan.md) | Partially fulfilled | Deterministic calculations, typed facts, metadata applicability, approved citations, fallback and review exist. Broad topic understanding, [vector ranking](expanded-corpus-retrieval.md), useful bilingual model-authored readings and independently validated grounding remain incomplete. |

The §9.4 reading contract calls for a summary, individually cited claims, confidence and caveats. The experimental section contract uses packet references and server bindings. It does not qualify that whole contract or §9.5's one-repair flow end to end. The historical integrated run allowed no retries. Retain canonical retrieval. Phase 7.3 found no selected-citation improvement from vector ranking.

## What the live evidence establishes

[Phase 7.4B](assistant-integrated-live.md) parsed 12 selections. Subjects or levels matched on 10/10 positives but complete decisions matched on 8/12. Two compound requests lost a field and the birth overview became a single fact lookup. The model guessed MD on an ambiguous question. A single-call response pattern is consistent with the [transport limitation](assistant-integrated-transport.md). Its exact cause is unknown.

Both unfamiliar evidence requests and both substitutions succeeded. D60 was withheld. Integrated coverage was 9/9 versus 7/9 deterministic, with 12/12 versus 10/12 required citations. Fallback supplied six of the twelve. The unfamiliar Saturn question had a fact but no supporting interpretation. Reported spend was zero.

All six generation responses decoded. Two failed character checks and two triggered security checks. Their text was unavailable, so neither the exact triggers nor semantic fidelity can be reconstructed. Neither surviving draft qualified. Developer review found incomplete attribution and uncertainty in one. Venus returned English for requested Nepali and added unsupported personal themes. Previously the automated proposition check could reject the wording without a separate requested-language verdict. There is no retained Nepali draft, confirmed fully supported false rejection, or evidence of successful generated synthesis or birth-balance handling.

## One planning response

The [compiler](../../backend/app/ai/structured_intent.py) consumes one bounded JSON object and rejects duplicate keys, unknown fields, coercion, unsupported enums and repeated fields. The [local rehearsal](../../backend/app/services/structured_rehearsal.py) accepts only supplied bytes and has no API registration. No account, chart, access, dates, SQL or budget fields are available.

| Intent | Server compilation |
|---|---|
| `read` with one planet and 1–3 unique fields | Sign or house → `get_planet_placement`. Nakshatra or Pada → `get_nakshatra_details`. Dignity → `get_planetary_dignity` for classical bodies. |
| `interpret` | One `retrieve_approved_knowledge` per field for that planet. The shared list resolver allows up to two interpretations to reserve room for a missing-source notice. |
| `occupants` | `get_house_details` for house 1–12. |
| `active`, `timeline` | `get_active_dasha`, `get_dasha_timeline` with explicit MD, AD or PD. Boundaries use server time and exclusive ends. |
| `division`, `transit` | `get_divisional_placement` for D9/D10, or `get_transit_details` for the named body. |
| `overview` | Exact validated topic. The existing aggregator computes house rulers, ruler dignity, birth, planet, career, education, relationships, periods, placements, dignity, divisions and transits with at most two explanation targets. |
| `clarify`, `abstain` | No model-selected tools. A mismatched control on a known safe request may still receive the deterministic answer. |

The server screens input and resolves scope, topic or validated prior focus independently. Mandatory calls must all be present. Only explicitly permitted extras can pass. Server order fixes part and citation references. Incomplete proposals are discarded in full. Mixed-operation or multi-planet batches outside this compact representation use existing deterministic handling. A plausible unknown proposal never authorizes a read. Bare Dasha requests need clarification. A named overview requests all three levels, with the existing MD explanation only inside that summary. A prior AD can authorize its end date.

The nine LangChain tools and LangGraph still execute one batch of at most three ordinary calls. Existing session, owner, current chart, engine, settings, typed applicability and exact evidence checks govern release. The rehearsal checks the session again on entry and restores only bound temporary context. No historical case key is imported by the planner. Native selection, historical requests, fingerprints and ledgers are unchanged.

## Language, security and realization

The [language veto](../../backend/app/ai/reading_language.py) uses the requested packet locale independently of question script. Romanized or mixed questions can request either language. For each sentence it requires English grammatical and predicate evidence or Nepali predicate forms and additional vocabulary. A small proper-name list allows cross-script terms without counting names alone as evidence. Romanized Nepali output is outside this Devanagari target. A wrong or uncertain claim stays deterministic even on reviewed replay. The diagnostic contains only a stage, fixed code and bounded location. This heuristic can miss mixed prose and reject valid unfamiliar constructions. It does not measure fluency or entailment.

Offline controls reproduced a rejection of ordinary U+00A0 spacing. Converting it to an ordinary space before all identifier, instruction and Unicode checks preserves word boundaries. NFC transliteration, Devanagari marks, decimals, degree signs and ordinary punctuation already worked. Markdown, URLs, IDs, hidden controls and embedded instructions remain blocked. These fixtures do not identify the four lost responses.

The [outline preview](../../backend/app/ai/proposition_preview.py) accepts each available evidence key once and a choice of relation or qualification first. The caller supplies original and fresh server plans. Any change, missing proposition, digest mismatch or failed language or semantic check withholds the preview. Each unit retains its citation, approval, fact binding and limitation. Bilingual Moon and opening Ketu controls preserved attribution, conditions, duration and uncertainty under reordered sections. A contradictory sentence fails on its own even with a valid caveat. The outline controls order and emphasis only. Wording remains deterministic. Free-form generation gives more wording freedom, but the evidence does not support automatic verification of that freedom. No grammar expansion across the corpus or release exception is warranted.

## Offline results

The combined run passed 428 focused tests. Ruff and targeted mypy with `--follow-imports=silent` passed on the 11 changed Python files. A broader mypy invocation also reported pre-existing errors in imported test fixtures. This is not a repository-wide type check.

* [Twelve regressions and sixteen frozen developer cases](../../backend/tests/unit/test_structured_intent.py) used handwritten JSON. All twelve HTTPX mock round trips returned a decodable contract in one request. This tests local serialization only. No provider schema acceptance or new model accuracy was measured.
* For the original twelve, nine proposals matched independently resolved targets including two controls. Cases 1, 2 and 10 remained unverified and prompted clarification even with key-consistent proposals. Follow-ups used seeded references. Cases 7–9 used overview topics, so their planning representation differs from the original raw call key. Incomplete, wrong-operation and wrong-subject proposals on case 5 still yielded both deterministic citations with zero selection credit.
* The 16-case set gave nine matches, three deterministic fallbacks, three blocked guesses and one unverified proposal. All expected dispositions passed. Negative proposals were intentional. The set is a regression fixture, without an independent holdout. Four additional English, Nepali, Romanized and mixed requests each returned two requested-language citations through the deterministic route. Sign plus dignity now preserves sign in Nepali and Romanized Nepali.
* [Reliability controls](../../backend/tests/unit/test_reading_reliability.py) include wrong-language fallback through a mock assistant, missing conditions, unsupported personal conclusions and changed approval. Session substitution and revocation are tested with doubles. No new database, provider, browser or human evaluation ran.

## Protected assessment and operator expiry

On 14 December the local blinded packet contained two complete randomized pairs. The three role forms each had two unanswered items. Only completeness, expiry and status were checked. Mapping stayed sealed. Keep developer conclusions separate. No outside review, export or authority extension. Historical assessment ends **19 December 2026 at 23:59 Nepal time**. Its materials are outside the following procedure.

The Phase 7.4B timer was running but cannot survive reboot. Use this operator procedure at expiry and after any restart until verified complete. **Stop review at 21 December 2026 at 20:00 Nepal time** (14:15 UTC), including if the machine is off. At the first subsequent startup, check cleanup before any other use. Never open expired review content.

1. Under the original local account, verify the system clock and exact root `D:\DevSecrets\Kundali\phase74b`. The existing `expire_review.py` must hash to SHA-256 `64e0024eb93234eaab6727dfb7511491574dff45c36a2df735f7c122c93e67a4`. Verify no path redirection, reparse points or substitutions, and the existing closed receipt. Stop on any mismatch.
2. From that root use `D:\SYP\Kundali\backend\.venv\Scripts\python.exe -B .\expire_review.py --check`. This read-only check found 24/24 files and the exact +05:45 cutoff before expiry. The only targets are root DPAPI files named conditional, ash, context, sat, venus and verified, plus review DPAPI files numbered 1–12 and named blinded, mapping, developer, native-nepali, practitioner and reader. Verify the exact list before deletion.
3. Before cutoff leave all files in place. At or after cutoff let any active timer complete. If files remain and no timer is running, repeat the checks and run the same command once with `--until-expiry` replacing `--check`. The existing script rechecks time and paths and removes only present allowlisted files. Never run concurrent copies or use recursive deletion.
4. Repeat `--check` and confirm zero present. Retain the count receipt, authorized aggregates and closed accounting ledger. If interrupted, recheck paths and time before resuming only the outstanding items. No cleanup ran in this phase.
