# Grounded response composition

19 December 2026 · Started at verified origin/main `3418e9e` · **Offline gate passed. Hosted work awaits authorization.**

The [project plan](../Kundali_Project_Plan.md) gives the application control of astronomical calculations and evidence. [Earlier generation](assistant-integrated-live.md) produced zero automatically releasable explanations in six attempts. [S-L](assistant-v21sl.md) preserved semantics in 10 of 19 planner attempts despite valid structure. [T.2-L](assistant-v21t2.md) stopped on context. Those experiments remain closed.

## What can change

The optional launch command is `./scripts/academic-demo.ps1 Start -Prototype -MockComposer` on the existing academic installation. The launcher rejects the switch outside prototype startup. The setting defaults off. The mock has no provider client. Only the stateless prototype route calls it, after normal authorization, context handling, retrieval, approval rechecks, grounding and clarification. Ordinary chat, stored turns and their reconstruction keep their existing wording. Context tokens and feedback still use the final validated response. No frontend rendering logic changed.

For simple house and sign placements the application builds a short list of verified sentences per supported part. A composer receives language, ordered response-local fact and source references and permitted sentences. It must compose the reply by returning one complete sentence for each reference in order. The mock chooses the final option. Linked phrasing is available for adjacent placements of the same planet. Approximate times retain explicit uncertainty. Other supported facts within an eligible response can only keep their original wording. Standalone calculations, overviews, general explanations, historical charts, refusals and absent evidence bypass composition. Missing parts stay local.

The validator independently reconstructs the options, requires exact reference, sentence, order and count agreement and revalidates the response schema and byte limit. No free text, citation metadata, passage, operation or extra field can be supplied. An invalid part discards the entire proposal. The asynchronous mock has a 250 ms deadline. The deterministic answer survives timeout, malformed output and adapter exceptions. No generated tokens reach the browser before validation.

Source aliases bind to the same part’s already verified citation and exact passage locally. No excerpt goes into a packet. No external processing permission is inferred from display approval. The [332 revisions](assistant-v21k3.md) were left untouched and were not recounted. [K.2 candidates](assistant-v21k2/README.md) remain excluded pending genuine approval. No database connection, credential access, model installation, publication or hosted request was needed.

## Paired evidence

[Route exercise](../../backend/tests/composition_lab.py) and [assertions](../../backend/tests/unit/test_composition.py) run the application chat handler twice per input. They substitute synthetic session, identity, snapshot, approval rows, installation guard, token emission and observation storage. Real recognition, tools, keyword matching, claim validation, rendering and response serialization run locally. This tests the response boundary and cannot establish database-backed authorization or persistence. The feasibility gate requires complete retention, zero unsupported releases, exact fallback for all faults, both languages rendering and all five architecture contracts.

| Paired requests | Deterministic | Mock |
|---|---|---|
| Eight answerable questions including Romanized Nepali and mixed script | 8 complete | 8 complete |
| Two repeats with approximate birth time | 2 conditional | 2 conditional |
| One compound question missing an explanation | 1 partial | Same fact and gap |
| Missing source alone and prohibited prediction | 2 withheld | Both unchanged |
| Chart claims with correct subject, placement and certainty | 13/13 | 13/13 |
| Passage, digest, citation and claim binding | 3/3 | 3/3 |
| Request meaning and coverage against fixture expectations | 13/13 | 13/13 |
| Unsupported claims released | 0 | 0 |

Fourteen injected failures returned the original answer object in 14/14 cases. They covered timeout, exception, malformed or oversized JSON, duplicate keys, changed source, fact or value, prediction, interpretation, operation, missing or extra claim and reversed order. These are authored tests on a small known set. They provide no estimate of model accuracy.

**Language assessment is provisional.** Of the eight main answers, all four English baselines and all four English mock answers read clearly to the author. The strongest English improvement was the two-part answer, where “Mercury is also in house 9” connects the second fact. The added introduction on single answers can be unnecessary. All four Nepali mock answers use native-script placement names throughout, compared with zero of four raw API baselines. For example, “Moon 5 औँ भावमा छ।” becomes “तपाईंको कुण्डलीमा चन्द्रमा पाँचौँ भावमा छ।” The existing UI already localizes some chart facts, so this overstates the visible gain. Both compound answers use an explicit connection in the mock versus neither baseline. No added knowledge or explanation depth was demonstrated. The mock cannot establish a preference for hosted composition over local phrasing.

**Verification.** 234 focused Python tests, 12 frontend chat tests, all five import contracts, focused Ruff and mypy, frontend source and browser-test ESLint, TypeScript and the prototype build passed. Repository-wide frontend lint encountered an inaccessible historical Playwright cache. Source lint excluded that cache. Chromium checked English desktop with progressive display and Nepali mobile with reduced motion, including final wording, the approved synthetic passage and opened citation ID. The English test also observed the stable accessible copy. No independent accessibility audit occurred.

The ordinary production build and the existing English and Nepali Chromium saved-conversation checks passed separately with simulated persistence. The database-backed launcher was not run. The existing AI report now reports stale code. Its refresh uses a SQLite fixture session and was left pending under the database restriction.

To reproduce, use the D-drive environment and backend virtual environment. Run `python -m tests.composition_lab` and `python -m pytest tests/unit/test_composition.py` from backend. For the browser test serve `tests.composition_lab:app` on loopback port 8419 with Uvicorn, build and serve Next on loopback 3219 with `NEXT_PUBLIC_ASSISTANT_PROTOTYPE_ENABLED=true` and `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8419/api/v1`. Set `KUNDALI_CHAT_TEST_ORIGIN=http://127.0.0.1:3219` and `KUNDALI_COMPOSITION_TEST=1`. Run `node --test --test-name-pattern="connected composition" e2e/chat-browser.test.mjs` from frontend. Playwright supplies auth and chart fixtures and forwards only the synthetic chat body to the loopback route.

## One proposed hosted diagnostic

Use Groq `openai/gpt-oss-120b` because the [strict schema mode](https://console.groq.com/docs/structured-outputs) supports it and its earlier structured responses give a useful baseline. The [public free plan limits](https://console.groq.com/docs/rate-limits) list 10 RPM, 100 RPD, 8K TPM and 200K TPD. Actual organization limits and [zero data retention](https://console.groq.com/docs/your-data) require fresh confirmation. Public documentation does not establish account status.

The [credential-free rehearsal](../../backend/tests/composition_packets.py) creates eight bodies from synthetic cases 0–7 in order, with approximate time for 6 and 7. Only verified sentence choices and local aliases leave the fixture boundary. No question, account, birth details, chart record, prior dialogue, source text or real citation ID is included. Run `python -m tests.composition_packets` from backend. SHA-256 of the newline-joined UTF-8 bodies is `7812e244da2f9a2c74947c44a2a1c5b7913eb28726d5c0ed32c931839f7f559a`. Body sizes range from 1,076 to 1,423 bytes.

**Authorization requested for one run only.** Before credential access require explicit owner permission and confirmation of a dedicated idle free-only project, no paid spillover, $0 billing, available quota and global zero retention. Recheck the signed manifest. Any uncertainty blocks dispatch. Use only the designated credential locally for authentication with the fixed Groq chat completions endpoint. No key in chat, logs, prompts or files. No production traffic.

- Reserve each attempt once before sending. At most eight sequential nonstreaming calls, at least 61 seconds apart, 1,024 completion tokens each, 20 seconds hard deadline per attempt. Reserve 4,096 total tokens per attempt including framing, 32,768 total. No redirects, retries, repair, substitutions, probes or automatic restart.
- Stop on transport error, quota or billing concern, unexpected model, missing usage, truncation, validation failure or any safety or privacy discrepancy. Return the original local answer on failure. Record only case number, timings, usage, validity, selected option indices and fallback reason on D. Discard raw replies.
- Require 8/8 valid complete proposals preserving all 10 facts, two citations and two uncertainty notices, with zero unsupported claims. Compare with both deterministic baselines, counting unchanged wording and fallback separately. Reconstruct accepted text locally from indices. Seek blinded independent English and Nepali reviews of readability, naturalness, completeness and appropriate detail, allowing ties. Without those reviews no language-quality win can be claimed. Even a perfect result grants no serving or publication approval.
