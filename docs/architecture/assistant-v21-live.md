# Assistant V2.1 controlled run

15 December 2026 · [Original protocol](assistant-v21.md) at 3cd48b04b8fdcb0140321282bc845545304ca56a.

## Pre-dispatch amendment

The owner replaced Google 3.1 with **gemini-3.5-flash-lite** before the first reserved dispatch. Google lists [3.5 Flash-Lite](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite) as stable, with structured output, 1,048,576 input and 65,536 output tokens, [minimal thinking](https://ai.google.dev/gemini-api/docs/thinking) and free access. The [structured output subset](https://ai.google.dev/gemini-api/docs/structured-output) still needs on-wire verification. [Deprecations](https://ai.google.dev/gemini-api/docs/deprecations) lists 7 May 2027 as the earliest shutdown for 3.1 and no announced date for 3.5. Any further migration needs separate qualification. No 3.1 results carry over.

Only Google endpoint selection and list accounting changed in the original harness. POST to https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent with the same approved bodies. Standard USD per million text tokens is $0.30 in and $2.50 out. Original token assumptions imply $0.09248 for Google plus $0.04624 for Groq at list prices. Actual permitted spend remains $0. [Google unpaid terms](https://ai.google.dev/gemini-api/terms) allow human review and improvement use, with [55-day abuse monitoring](https://ai.google.dev/gemini-api/docs/usage-policies) and no overall deletion promise. No sensitive or confidential inputs.

The replacement fingerprint is `3f22b4c0d1775099c161269b2d35e7bb62bc4c2f9ac7814006769a1eeabe109c`. Both body manifest hashes from the original protocol remain unchanged. The 60 reserved questions, eight bilingual explanation requests, prior foci, schema, prompts, generation controls, matched baseline and all scoring rules remain frozen. Only these allowlisted public synthetic bytes may leave. No retries, extra controls, substitutions, tools, tracing, user data, real charts or knowledge passages.

## Operator controls

[Driver](../../backend/tests/v21_live.py) · [Review](../../backend/tests/v21_review.py) · [Mock verification](../../backend/tests/unit/test_v21_live.py)

Use the established D-drive environment and the matching Windows account. Verify the restricted D-drive parent ACL, protected key availability, current dashboard evidence and exclusive quota headroom before using the driver. A decryptable credential alone cannot establish account status. Check [Google rate limits](https://aistudio.google.com/rate-limit), [Groq billing](https://console.groq.com/docs/billing-faqs), [limits](https://console.groq.com/settings/limits) and [ZDR](https://console.groq.com/settings/data-controls). Retain no screenshots or account identifiers in Git.

Supply one Account to tests.v21_live.run at a time with the exact model, UTC check timestamp in seconds, confirmed minute quotas, conservative remaining daily allowances, adult eligibility, free-only status and Groq ZDR. Use None for tokens_left only where no daily token ceiling applies. Recheck on a stale observation or interrupted session. Keep the same D-drive budget directory across restarts. Budget slots are bound to vendor and ordinal. Exclusive flushed receipts precede each POST. Missing settlements fail closed, failed requests consume their slots, and expiry is enforced through 31 December 2026 UTC. HTTPX retries, redirects, environment proxies and alternate destinations are disabled. Pace with rolling request and usage windows plus room for the next request. A missing Groq token header costs a full minute of pacing.

DPAPI protects final synthetic text and outcome records separately. Only fixed metadata and a digest go into the pre-send receipt. The local tests.v21_review.review function reports safe metrics, including header, first body chunk and total timing. Completion totals may include hidden reasoning. Distinguish billed cost from list estimates. No reasoning or provider error body is retained. Draft expiration is checked on run and review. Invoke purge on the protected store by seven days after capture and before 7 January 2027 UTC if no earlier cleanup occurs. There is no background task. Do not retain raw drafts in Git. Independent quality judgments remain unavailable until separately adjudicated.

Keep the Romanized certainty gap, other safety controls and passage veto on negated prediction language as activation blockers. A numeric gate pass alone cannot approve use or trigger V2.2.
