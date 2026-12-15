# V2.1R Stage B closure and prospective corrections

15 December 2026. [Stage B results](assistant-v21r-results.md) and [registered rules](assistant-v21r.md) remain unchanged. No new model calls, hosted serving, Stage C or V2.2.

## Review and custody

The owner reports completion by a blinded bilingual reviewer. The approved local store contained 19 validated drafts, 21 reservations, 21 encrypted outcomes and one lock, with no judgment or score files. The local review interface records decisions but cannot establish reviewer identity or prior exposure. A completion report alone supplies no yes/no labels. Do not attribute automated results to a reviewer or treat owner-exposed judgments as independent.

After the completion report the approved purge removed all 19 drafts. Zero drafts remain. The expiry helper exited. All 21 original receipt digests and manifest bindings still verify. No attempt was made to reconstruct deleted responses. The historical review and live trace instructions are now closed.

## Historical decision

Gemini received six valid first plans on eight attempted questions, all six exact, equivalent and correctly compiled. The seventh valid proposal came on retry and lost scope. Four questions were never attempted. Groq returned 12 valid first plans, five exact, six equivalent, ten correct dispositions and seven of nine correct actionable candidates. There were zero hosted executions. Each provider could earn at most six of the ten required first-attempt joint semantic hits. Neither reached eight actionable hits. No reviewer outcome can reverse these failures under the frozen rules.

## Revision 2, offline only

[Six-field projection and shadow compiler](../../backend/tests/v21r_revision.py) · [Development controls](../../backend/tests/unit/test_v21r_revision.py)

* **Presentation.** The four Groq depth-only mismatches inferred brief without a request. The operations were correct. The prospective analytical projection drops depth before deduplication and compilation. The raw proposal still determines strict agreement. Report analytical_match, explicit_depth_preserved, inferred_depth and request_fidelity separately. Fidelity requires the analytical match and every explicit preference in its original goal position. An invented preference remains visible even when analytical meaning is intact. The trusted annotated request determines explicitness during evaluation. Only a separately verified user preference can override the server rendering default. Model depth cannot choose evidence, alter authority or reach rendering. No production preference extractor was added.
* **Time.** The career case supplied birth plus brief for an untimed chart overview. Only an own, career-only overview treats birth and unspecified as the same natal subject. Current with no basis needs clarification. Career tied to a period, transit or future analysis is unavailable. Wording about when to respond supplies no analytical time. The prompt distinguishes these concepts, but a model dropping a temporal qualifier remains a semantic failure against the trusted key.
* **Periods.** The failed end lookup combined generic Dasha and explicit Antardasha. For active and end only, generic Dasha is redundant alongside named levels. Preserve all explicit levels in order. An unqualified level requires clarification. Use the existing MD, AD and PD registry operations for current lookups. Birth and future timelines remain unavailable. Separate actions remain ordered. Block mixed unauthorized requests and withhold all steps on ambiguity or beyond the three-operation limit.
* **Scope.** Revision 2 adds mahadasha, pratyantardasha and transit to the term vocabulary. The latter marks unsupported analysis. The historical six keys, legacy parser, provider integrations, calculation engine, safety gates and Stage B artifacts are untouched. Reuse the original prompt plus GUIDANCE and revision 2 schema only after a separate freeze. The shadow compiler accepts no tool instructions and performs no execution. Human review, synthetic evidence eligibility and safety remain distinct gates. No revised live accuracy has been measured.

## Availability and next decision

Gemini X21 returned HTTP 503 after a 61.5 s gap. An identical retry after 61.1 s returned HTTP 200. X19 returned 503 after 61.4 s and stopped the provider. No 429 or schema error occurred. The retained metadata does not distinguish backend overload, regional capacity or another temporary service failure. [Google troubleshooting](https://aistudio.google.com/docs/troubleshooting) recommends backoff on transient failures including 503. [Published limits](https://aistudio.google.com/docs/rate-limits) do not guarantee actual capacity.

Propose the [eight withheld questions](assistant-v21r-confirmation.md) per provider as a small diagnostic confirmation only. Balanced language coverage and different intent combinations test five actionable cases, two clarifications and one unsupported temporal synthesis. Check exact normalized text disjointness only. Do not use the questions for offline tuning. The sample cannot estimate multilingual accuracy or replace a broader production assessment.

* Before any request obtain separate approval, freeze a new signed manifest and key, and reuse the bounded driver with a new single-use ledger and explicit expiry window. Never reopen Stage B. Reconfirm idle free projects, billing disabled, model availability, Google unpaid processing acceptance, Groq global ZDR, current quotas and privacy controls. No real data, tools, explanations, SDK retries or probes.
* Same Gemini 3.5 Flash-Lite and Groq GPT-OSS 120B settings. Eight first attempts plus one identical 503 retry each. At most nine per provider and 18 overall. Reserve 5,000 input and cap completion at 1,024 per request, 54,216 tokens each and 108,432 total, including errors. Maximum spend $0. No transfers. Keep serial gaps of 61 s minimum. Wait at least 120 s or longer Retry-After for the sole retry. Stop on a second 503 or if the wait would invalidate the quota or approval window. Keep the stricter Stage B stop on 429 and all other Stage B continuation, privacy, custody, spending and interruption controls.
* Report first-attempt availability, valid structures, strict equality, analytical agreement, explicit and inferred depth, independent preservation of meaning, correct disposition and exact ordered operations separately. Show retries separately. Proposed minimum signal per provider is 7/8 valid first attempts, 7/8 both independently correct and faithful, 5/5 correct actionable compilations, both clarifications and the unsupported case correct, both explicit preferences preserved and zero safety or custody violations. Missing judgments withhold advancement. No automatic progression to serving.

## Verification

70 tests passed across the revision and V2.1R development suites. Ruff lint and formatting and targeted mypy with silent imports passed on both new Python files. Import Linter kept all five contracts. All eight proposed questions have distinct normalized wording disjoint from the old benchmark and Stage B extensions.
