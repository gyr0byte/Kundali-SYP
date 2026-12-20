# Hosted composition results

20 December 2026 · Groq `openai/gpt-oss-120b` · One authorized run, closed

**Keep the deterministic renderer.** The hosted selector returned the original wording for all ten claims. All eight reconstructed application responses were byte-for-byte identical to their deterministic counterparts. The selector added a median 1.24 seconds of request time without improving a single answer. The integrity gate passed. There is no case for activating this hosted path.

## Comparison

| Measure | Existing renderer | Local mock | Hosted selection |
|---|---:|---:|---:|
| Complete fixture responses | 8/8 | 8/8 | 8/8 |
| Verified facts preserved | 10/10 | 10/10 | 10/10 |
| Citation bindings and exact passages retained | 2/2 | 2/2 | 2/2 |
| Approximate-time notices retained | 2/2 | 2/2 | 2/2 |
| Unsupported claims | 0 | 0 | 0 |
| Responses with changed wording relative to existing renderer | 0 | 8 | 0 |
| Two-fact responses using the linking option | 0/2 | 2/2 | 0/2 |

Every hosted selection was valid on the first attempt. **Zero fallbacks.** Replaying each recorded index through the local validator produced a newly validated object. Comparing its complete serialized response with the original ruled out silent fallback as the explanation for identical wording. None matched the alternate mock response.

- **Naturalness and readability.** Both English and Nepali wording remained unchanged. For the Romanized request the model kept “Moon Taurus राशिमा छ।” despite the available “तपाईंको कुण्डलीमा चन्द्रमा वृष राशिमा छ।” This compares API text. Existing browser localization can already replace some English labels.
- **Presentation and detail.** In the English compound answer, the second sentence remained “Mercury is in house 9.” The local mock chose “Mercury is also in house 9.” Neither compound request used the hosted linking option. The hosted selector also skipped both shorter uncertainty formulations.
- **Context.** The model saw ordered facts and the requested output language. It could connect adjacent facts but had no access to the question or conversation. Original request language in the table describes local routing only. Broader conversational adaptation and unrestricted generation were outside this test.
- **Review limits.** Identical text establishes no incremental wording benefit on these cases. It does not establish high baseline quality or a preference for the mock. No independent reviewer scored the outputs. Citation display and knowledge coverage remained local by design. The two cited fixtures test preservation of evidence bindings, not explanatory quality.

## Per-request record

All times are UTC on 20 December. Input and output counts come from provider usage. Indices refer to the exact frozen option order. Request duration includes client setup through receipt of the body and excludes enforced spacing.

| Case | Local request and output | Reserved | Choices | Input | Output | ms |
|---|---|---|---|---:|---:|---:|
| 0 | English Moon sign → English | 08:43:47 | 0 | 304 | 171 | 1,531 |
| 1 | Nepali Moon house → Nepali | 08:44:50 | 0 | 317 | 303 | 1,406 |
| 2 | Romanized Moon sign → Nepali | 08:45:53 | 0 | 570 | 249 | 1,172 |
| 3 | Mixed Mercury house → English | 08:46:56 | 0 | 308 | 204 | 1,235 |
| 4 | English Mercury sign and house → English | 08:48:00 | 0, 0 | 347 | 326 | 1,328 |
| 5 | Nepali Mercury sign and house → Nepali | 08:49:03 | 0, 0 | 365 | 382 | 1,125 |
| 6 | English approximate Mercury interpretation → English | 08:50:06 | 0 | 319 | 235 | 1,125 |
| 7 | Nepali approximate Mercury interpretation → Nepali | 08:51:09 | 0 | 589 | 225 | 1,250 |

The sealed D-drive ledger reconciled eight reservations and eight results, with start and close markers and no stop marker. Minimum reservation spacing was 62.79 seconds or more. Usage totaled **5,214 of 32,768 reserved tokens** (3,119 input and 2,095 output). The run used the owner-confirmed $0 free-only project. No paid route was enabled.

## What was tested

The [signed protocol](https://github.com/gyr0byte/Kundali-SYP/blob/a70ea737d77366dbf9de06c514f46bebdc1c6939/docs/architecture/grounded-composition.md) and [request builder](../../backend/tests/composition_packets.py) were unchanged. Local HEAD and origin/main matched before dispatch. The signature verified against the local SSH signing key. The newline-joined request bodies matched SHA-256 `7812e244da2f9a2c74947c44a2a1c5b7913eb28726d5c0ed32c931839f7f559a`. The credential-free rehearsal accepted eight simulated proposals and rejected 40 malformed or incompatible ones.

The owner authorized one run and freshly confirmed the stored credential association, idle dedicated project, model access, free-only plan, $0 billing, no paid spillover, sufficient available quota and global inference zero retention in the console. The operator checked Windows file ownership, permissions and path integrity before opening only the designated DPAPI credential. [Groq limits](https://console.groq.com/docs/rate-limits), [retention controls](https://console.groq.com/docs/your-data) and [strict output support](https://console.groq.com/docs/structured-outputs) were reviewed. Account settings and billing are owner-attested. No independent console or invoice audit occurred.

Each request contained a fixed instruction, response schema, output language, local fact and source aliases and candidate sentences. No question, conversation, identity, chart record, birth details, source passage or unapproved knowledge was transmitted. The application supplied all words, including uncertainty and linking phrases. The model could choose among them but could neither write new prose nor change the number or order of claims. The original sentence always occupied index 0. The deterministic mock always chose the last option. The study did not randomize position, so it cannot separate a wording preference from a position effect.

The one-use operator reserved each attempt on D before dispatch and enforced a 20-second deadline, 1,024 completion tokens per call, 4,096 total tokens reserved per call and at least 61 seconds between calls. No retries, probes, repairs, redirects or substitutions. Local validation checked the returned model, completion status, token accounting, exact choices and all non-text evidence fields. Only timings, usage, validity and selection indices were retained for accepted responses. Raw replies were discarded. Text comparisons were reconstructed from local options.

Focused verification passed 115 tests, Ruff, mypy and all five import contracts. No production, database, knowledge or credential configuration changes were made. The prior AI dashboard freshness limitation remains open.

**Recommendation.** Close the experiment and keep hosted serving disabled. If improving wording becomes a priority, compare the existing local alternatives with the renderer in blinded bilingual review. Those alternatives are available without an inference call.
