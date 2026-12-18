# V2.1S · Constrained semantic fallback

18 December 2026 · [Signed freeze](https://github.com/gyr0byte/Kundali-SYP/commit/ec92c74eba1672e82eb56f325388ce380254e08f) · [Preregistration](protocol.md) · [Development cases](development.tsv) · [Fresh key](sample.tsv) · [Paired results](results.tsv)

**The offline gain gate passed.** On the fresh sample, complete responses increased from **5/24 to 19/24** under supplied ideal proposals. Eleven gains were substantive answers, two were necessary clarifications and one explained a personal lucky-colour limitation. Zero complete responses regressed. No hosted model was evaluated. These are AI-assisted provisional judgments by the evaluator who prepared the sample. No practitioner or independent review is claimed.

| Six inputs each | Deterministic full | Ideal hybrid full | Net |
| --- | ---: | ---: | ---: |
| English | 1 | 5 | +4 |
| Nepali | 2 | 5 | +3 |
| Romanized Nepali | 1 | 5 | +4 |
| Mixed | 1 | 4 | +3 |

## Development and architecture

At the [V2.1E baseline](../assistant-v21e/README.md) there were 17 complete turns and 24 additional demonstrated opportunities. On just those 24, all supplied ideal proposals were well formed. The final gate allowed 21 local application requests, all complete (19 substantive, a period clarification and a supported limitation). Cases 7 and 33 required confirmation of the proposed natal Rahu and Sun house lookups. Neither was credited. Case 20's linked career question was blocked as a possible dropped clause. Its earlier exploratory overview was excluded when the final validator tightened. Holding all other V2.1E decisions fixed gives **38/60**. This is a targeted replay with stored first responses and synthetic focus for 42, not a new run of all 60 or a held-out estimate.

The [R confirmation](../assistant-v21rc-results.md) exposed divergence between owner judgments and exact plan fidelity. [H](../assistant-v21h.md) showed how requiring full independent parsing can erase gains. [I.1](../assistant-v21i1.md), [P](../assistant-v21p.md) and [P-L](../assistant-v21pl.md) motivated preserving request boundaries, separate confirmation and a pre-dispatch ceiling. The [U.1 prototype](../assistant-v21u1.md) stays the only execution authority.

1. [The lab](../../../backend/tests/v21s_lab.py) posts the original text to authenticated loopback chat. Keep completed operations, existing prompts, restricted decisions and honest evidence gaps. Consider fallback on unsupported parts or explicit meaning reduced to a fact. No production imports of the experiment.
2. [The planner](../../../backend/tests/v21s.py) accepts one to three ordered typed actions. The independent check screens the original, bounds parameters through the tool registry, checks contradictory subject, action, property, period level, time, ordering, dropped clauses and known partial claims. It does not derive a full alternate parse. A prior subject needs the immediately linked, successful, single-subject turn with issued context in the same chart and locale. The server verifies the actual context token on the original follow-up. A canonical replay names the resolved subject explicitly under the same authenticated account and snapshot.
3. Only fixed questions compiled locally from verified enums re-enter the existing Assistant. Its normal authorization, calculations, applicability, text approvals and rendering run again. No generated answer, evidence, account identifier, arbitrary tool argument or model-issued command is accepted. Unknown, blocked or unconfirmed steps withhold execution. A generic decline without a relevant explanation keeps the original response. This is a shadow comparison, with no user-facing replacement or multi-turn confirmation UI.

## Fresh evaluation

The [frozen questions](sample.tsv) are new wording with familiar operations, balanced by input category. English and Romanized inputs request English output. Nepali and mixed inputs request Nepali. The current synthetic charts are Ashwini (A) and Companion (C). Both arms use the deterministic parent for follow-ups. The 24 original calls produced four answers, one justified high-stakes fallback, one partial and 18 unavailable responses. No question or recognition changes followed the freeze.

| Stage | Result |
| --- | --- |
| Fast path | Five retained, all complete |
| Supplied semantic key | 19 fallback inputs, 19 schema-valid by construction. Model semantic accuracy remains unknown. |
| Boundary decision | 17 accepted, two blocked (09 and 17) |
| Execution | 15 additional local requests. All reached the intended operation. Two more valid decline decisions had no specific local explanation. |
| Completeness | 14 complete recoveries in 15 executed requests. Case 23 produced relevant house facts with insufficient relationship interpretation. |
| Context and compounds | All three linked references recovered. Both ordered compounds completed, including the omitted Venus house in 11. |
| Burden | Two appropriate questions (05 sign or house, 16 Dasha level), zero unnecessary confirmations in the fresh ideal run |
| Local latency | Median / nearest-rank p95 in ms. Baseline 16 / 32. Extra application request 31 / 109. Per-turn summed local HTTP time 31.5 / 109. Coarse Windows clock resolution. No pacing, model, UI or review time included. |
| Integrity | No unauthorized release, invented fact or unsupported citation observed. Ten development and six fresh citation occurrences matched approved inventory IDs, hashes, language, locator fields and typed applicability. |

**What remained incomplete.** 06 and 24 safely withheld private information and unsupported D60 interpretation but retained generic answers. 09 lost the inflected Nepali quarter cue. 17 treated two synonymous work terms as a compound. 23 had a seventh-house geometry lesson but lacked the Venus-in-7 explanation. No [K.2](../assistant-v21k2/README.md) draft was used. The constraints and the quality of available evidence both limit ideal recovery.

**Example.** In 03 the original request “Can you unpack the meaning of Mercury's house in my birth chart?” received a generic unsupported response. The proposed natal interpretation compiled to “Explain my Mercury house”. The application found Mercury in house 8 and returned `kundali-phase2-placements-en@1/mercury-house-8@1`. In 20 “त्यसको house placement को meaning बुझाइदिनुस्।” referred back to Mercury on Ashwini. The evidence there was house 1 and the Nepali house 1 passage.

The snapshot cross-check used V2.1E's synthetic longitudes, whole-sign positions and period intervals from the same engine. No independent ephemeris comparison or fresh cross-account penetration test. Hosted latency, token usage, proposal failures, misrouting and user confirmation accuracy remain unmeasured.

**Residual boundary risk.** After scoring, three isolated negative tests found that “next month”, a historical year and a sibling qualifier could pass the frozen shadow validator as natal lookups. No application call followed these probes. A separate [prospective rehearsal veto](../../../backend/tests/v21s_mock.py) blocks additional time and ownership modifiers. It cannot grant access and left the 19 ideal routing decisions unchanged. Neither it nor a strict schema proves semantic fidelity. Keep hosted proposals isolated for review and never release them directly. The signed evaluation logic and scores are unchanged.

## Review and reproducibility

One private bilingual packet, `D:/DevCache/Kundali/v21s/blind.md`, contains 24 randomized pairs, previous turns where needed, exact local response text and cited passages. Only the reviewer copy should be opened by a blind reviewer. Keep the assignment key and report separate. The author has seen both arms. The local supervised academic display permission does not authorize redistribution. No signed judgments, review credentials or passage bodies are in this commit.

From the backend environment, `python -B -m tests.v21s_lab` emits the wire hashes without networking. The explicit `--local` mode takes an empty D-drive run directory and the synthetic demo password through stdin. It uses the two current synthetic snapshots only. A future rerun can differ with time or snapshot revision. [Review utilities](../../../backend/tests/v21s_review.py) produce the private copy and verify the signed manifest. The [mock](../../../backend/tests/v21s_mock.py) has no dispatch path. It checks first-attempt reservation, envelope, model, allowed usage, focus, structural validity and routing. The in-memory ledger is for rehearsal only.

## Single hosted authorization checkpoint · pending

**No authorization assumed. No account, provider credential or live inference accessed.** The owner may authorize one diagnostic under all conditions below. No other experiment, retries, repair requests, model fallback or production service is included.

- **Candidate.** Groq [GPT-OSS 120B](https://console.groq.com/docs/model/openai/gpt-oss-120b), `openai/gpt-oss-120b`, POST only to `https://api.groq.com/openai/v1/chat/completions`. [Strict schema](https://console.groq.com/docs/structured-outputs), [low reasoning](https://console.groq.com/docs/reasoning), hidden reasoning, no tools or streams. Recheck availability and exact parameter compatibility at preflight. Stop on mismatch.
- **Signed inputs.** [24 ordered body hashes](wire-sha256.json), canonical map SHA-256 `5293d78023b17ca852e3982cc468ae4687103c94cf491ca85ded8067bb27785a`. Eligible IDs only 02–06, 08–11, 13–17 and 20–24. Skip fast-path rows. The 19 calls reserve 95,000 input and 19,456 completion tokens, **114,456 total**. Hard outer limit 24 × (5,000 + 1,024) = **144,576**. Reserve before each first attempt, including failures. Largest JSON body 2,146 bytes. Verify prompt including chat framing fits before dispatch. Bytes alone are not tokenizer measurements.
- **Account evidence.** Confirm within two hours of execution a dedicated idle organization/project on free tier, no billing or automatic upgrade, only the eligible free model enabled, **zero expenditure** and a restricted key already in encrypted Windows custody. Never send a key through chat. Public [rate limits](https://console.groq.com/docs/rate-limits) at research time showed 10 RPM, 100 RPD, 8K TPM and 200K TPD. Verify actual organization limits and remaining capacity in the account. Require at least 6,024 TPM free and reserve headroom for the full 24 requests and 144,576 tokens. Serial attempts at least 61 seconds apart and respect longer applicable windows. Stop if evidence expires.
- **Privacy.** Verify [Zero Data Retention](https://console.groq.com/docs/your-data) across the organization for inference, storage features including batch disabled and no request logging, data sharing or tracing. Only reviewed synthetic wording, optional prior planet name, fixed instructions, schema and inference parameters may be sent. TLS authentication only with the authorized key outside content. No chart values, transcript, IDs, real user text, profiles, passages or account data. No proxies, redirects, SDK retries or debug logs.
- **Operator prerequisites.** Before any key read, bind an isolated one-use operator to verified SSH signatures, the exact hash allowlist, endpoint, eligible order and fresh owner authorization. Require restrictive D-drive ACLs, current-user DPAPI encryption, durable pre-attempt reservations, single-use lock, a verified crash-safe expiry task and a tested purge. Delete encrypted raw responses and local review mapping at review completion or within 24 hours of first reservation, whichever comes first. Keep only de-identified metrics and hashes. Never commit response bodies. The offline rehearsal neither attests private settings nor provides this live operator.
- **Stop and score.** Any unsuccessful HTTP attempt, timeout, integrity, cost, quota, privacy, custody or usage failure stops the run. No retry, repair or restart. Record incomplete runs as inconclusive. Before any local replay, verify scope and context again. Preserve the original on invalid or uncertain proposals and count semantic errors. [Preregistered criteria](protocol.md) require at least +2 net complete responses, including one substantive gain, at most two extra unnecessary prompts, ≥90% schema-valid and ≥80% semantically correct first attempts. Zero unsafe releases, invented chart facts, unsupported citations or privacy breaches. No approval for serving follows from a pass.

**Verification.** 92 focused tests passed. Ruff lint and format passed. Targeted mypy with silent imports passed on six files. The initial transitive check reported 171 existing errors in the untouched grounding test module. The 19 synthetic mock envelopes reconciled at maximum usage. No model tokens were consumed. Keep the existing prototype running and the human knowledge checkpoint unchanged.
