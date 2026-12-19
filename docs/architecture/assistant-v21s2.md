# V2.1S.2 · Strict structured output compatibility

**Groq GPT-OSS 120B accepted both frozen requests on 19 December 2026 UTC.** Both returned HTTP 200 and passed envelope, local type and scope checks. This establishes transport compatibility for these two bodies only. No chart action ran. Model accuracy and production readiness remain unmeasured.

| Synthetic input | Reservation UTC | Input / output tokens | Request through body |
|---|---|---:|---:|
| Which sign is my Ketu in? | 12:26:59.880 | 449 / 102 | 716.74 ms |
| My current Antardasha | 12:28:01.790 | 446 / 96 | 770.47 ms |

## Schema review

The [tests](../../backend/tests/unit/test_v21s2.py) regenerated the [frozen comparison bodies](assistant-v21s1-sha256.json) and verified their hashes. Both historical schemas required all fields and closed every object. The original used one array item shape with four string enums. The revision used four object alternatives under `steps.items.anyOf` and another `anyOf` for planet versus prior. [Groq documents strict mode for this model and permits unions](https://console.groq.com/docs/structured-outputs). No definite schema violation was identified. Nested alternatives could have exposed a provider constraint or generation failure. The prior [HTTP 400](assistant-v21s1l.md) lacks diagnostic detail, and changing the schema, instructions and inputs together cannot isolate its cause.

The [new adapter](../../backend/tests/v21s2.py) uses one array item with five required string enums for action, subject, field, level and temporal constraint. It strips only explicit unused values and validates the remaining arguments against the frozen capability types. The original context, authorization and evidence checks remain unchanged. The first offline rehearsal detected import-dependent subject enum ordering. An explicit enum restored the pinned bytes before signing.

[Provider errors](https://console.groq.com/docs/errors) are classified in memory from at most 8 KiB of JSON. Only exact allowlisted codes, types and parameter names produce recognized labels. Other errors use broad status categories and unknown parameters. Mock tests exercised redaction and mandatory stops. Neither live call exercised the error path.

## Controls

The owner confirmed [free-tier quota](https://console.groq.com/docs/rate-limits), private account, $0 billing without paid fallback and [global zero retention](https://console.groq.com/docs/your-data) at the 12:23:15 UTC preflight check. No independent invoice audit. The [signed operator and both SHA-256 pins](https://github.com/gyr0byte/Kundali-SYP/blob/25dd3867bddc473d9043dcd3aba75004a78c380d/backend/tests/v21s2_live.py) passed credential-free mock, crash, expiry, purge and restart checks. Focused verification passed 38 tests, Ruff and mypy on the new files.

The closed D-drive ledger reconciled two first attempts 61.91 seconds apart, **12,048 tokens reserved and 1,093 used**. No retry, repair, extra probe, residual sealed file or retained response text. The previous comparison stayed closed. Serving, databases, historical studies and knowledge approval were untouched.
