# V2.1S.1-L · Stopped Groq diagnostic

19 December 2026 UTC · [Frozen study](assistant-v21s1.md) · [Manifest](assistant-v21s1-sha256.json) · [Signed operator](https://github.com/gyr0byte/Kundali-SYP/commit/2833742a59075ad95e165e5a0a07ba724f53da87)

**Zero complete pairs.** Groq returned HTTP 400 for the first revised request, slot 01-1. The required transport stop ended the batch after two of 24 requests. The other 22 remain unsent. No retry, repair, additional probe, substitution or restart occurred. The comparison cannot establish a contract advantage.

## Observed evidence

Pair 01 asked “Which house is it in please?” after a locally verified synthetic Saturn sign answer. Both arms received the same question and planet focus. The original arm returned one schema-valid step without an explicit prior binding. The revised arm produced no scoreable proposal. A rejected request does not count as a semantic miss.

| Observed measure | Original 01-0 | Revised 01-1 |
|---|---:|---:|
| Successful HTTP response | 1/1 | 0/1 |
| Local schema validity | 1/1 | Unobserved |
| Exact ordered structure | 0/1 | Unobserved |
| Explicit prior binding | 0/1 | Unobserved |
| Canonical semantic equivalence | 0/1 | Unobserved |
| Correct authorized compilation, native / shared normalization | 0/1 · 0/1 | Unobserved |
| Verified local execution or decision | 0/1 | Unobserved |
| Complete grounded response, native / shared normalization | 0/1 · 0/1 | Unobserved |

The control applied the same frozen alias normalization to the whole question for both arms. It made no difference to the only scoreable proposal. No child chart operation ran and no citation was released. No other context cases, Dasha actions or levels, ordered compounds, account limits or date boundaries were reached. There are no paired wins or losses to estimate. No missing outcomes were imputed.

The previous offline result remains 10/12 versus 12/12 with ideal plans. Normalization alone recovered both differences in that rehearsal. No live estimate of normalization or model-contract gains is possible here. Judgments remain provisional, without independent bilingual assessment. The prior results and scoring code are unchanged. Deleted response content cannot be independently rescored.

## Preflight and custody

The owner confirmed the intended private account, free-only access with no paid fallback, global zero data retention and available quota without competing usage. The recorded preflight check was 12:14:56 UTC. [Groq rate limits](https://console.groq.com/docs/rate-limits), [retention controls](https://console.groq.com/docs/your-data) and [structured outputs](https://console.groq.com/docs/structured-outputs) were reviewed separately. Account conditions were owner-attested. The run was restricted to $0 with no independent billing audit.

The [launcher](../../scripts/v21s1l.ps1) verified SSH signatures and restricted D-drive custody. Before credential access the signed mock run reconciled 24 bodies, 144,576 reserved tokens, 22 native and 24 normalized complete outcomes. It tested altered bodies, incorrect order, abrupt exit, watchdog expiry, purge and restart denial. Focused verification passed 25 tests, Ruff and operator mypy with imported diagnostics silenced.

| Slot | Reservation UTC | Reserved | Reported input / output | State |
|---|---|---:|---:|---|
| 01-0 | 12:18:35.657 | 6,024 | 494 / 143 | HTTP 200, 881.19 ms |
| 01-1 | 12:19:38.770 | 6,024 | Unknown | HTTP 400, no timeout |

The post-stop check verified the signed manifest pin and operator revision, two ordered matching body hashes 63.11 seconds apart, one encrypted result and a transport stop marker. There was no success marker or residual sealed envelope. Exclusive receipts prevent resumption. **12,048 tokens reserved, 637 reported for the successful call.** Usage for the rejected call is unknown. No raw response, private identifier or credential is published.

## Decision

**Revise the experimental planner and retain deterministic serving.** The transport returns only status and timing on non-200 responses. The stop receipt retained the status, phase, count and timeout flag. HTTP 400 does not identify the rejected parameter. Strict mode and unions are documented, but acceptance of this specific nested schema remains unresolved. A future revision should validate the wire representation offline and support a narrowly allowlisted error category without retaining error text. There is no evidence here to favor replacement or adoption. The run is closed. No further dispatch, production change or knowledge activation is authorized by this result.
