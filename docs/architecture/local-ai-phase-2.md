# Local AI Phase 2

11 December 2026, starting from `bf8c3b4a4509778e1b950dbe134d46dcfe758747`.
Qwen3.5-2B ran on this laptop with full Vulkan layer offload. Its validated
intent and selection coverage did not justify integration. The classifier
diagnostic also found no accepted residual targets at the Phase 1 thresholds.

## Residual intent

Phase 1 required a classifier topic to match a complete answer from
`resolve_intent`. That conjunction cannot recover a question on which the
resolver produced no target. Phase 2 replayed the existing out-of-fold
predictions and separated what the classifier predicts from what the
application can verify. The offline experiment admits only residual
public-general requests under the existing safety, privacy and single-clause
gate. It excludes deterministic ambiguity. It uses `general_subject` to find
one canonical entity, constructs a typed planet, sign or house, and accepts
only an original span verified by `verified_general_span`. The predicted
category must agree with the verified target. Personal chart or Dasha evidence
and ownership checks stay in the deterministic application path.

| Result on the 48 public-general development questions | Count |
| --- | ---: |
| Independent subject and exact original span produced the gold typed target | 26 |
| No unique eligible public subject | 14 |
| Subject recognized, public-general admission denied | 8 |
| Character logistic topic matched among the 26 with a verified binding | 10 |
| Character logistic topic disagreed among those 26 | 16 |
| Character logistic exact residual targets at frozen confidence thresholds | 0 |

All six configurations had 7–10 exact residual targets before confidence
screening and zero afterward. None of the 112 chart, ambiguity or unsupported
examples produced a verified binding. The binder alone had greater coverage
than the classifier conjunction on this fixture. On the 12 previously
inspected screening prompts it independently recovered 12 typed targets and
matched 11 exact labelled span strings. These prompts were selected with
verifiable spans, so this measures the implementation on a known positive
slice. It is not an independent coverage estimate. The 10 screening controls
also produced no residual binding. Prioritize independent reviews of missed
public aliases, ordinal forms and spans, and collect diverse new families
before revisiting classifier calibration. Use separate evaluation for
personal and chart-scoped questions.

## Local Qwen qualification

The one acquired artifact was the text-only, Apache-2.0
`Qwen_Qwen3.5-2B-Q4_K_M.gguf` from `bartowski/Qwen_Qwen3.5-2B-GGUF`, revision
`7d26695454df6de5fbcce2e58681e62dae06ce43`. The publisher's LFS metadata
listed **1,396,198,496 bytes** and SHA-256
`57a1085840f497d764a7fc5d346922dbde961efb54cc792ea81d694fd846a1d8`.
Both matched the local file before loading. [Pinned model file and LFS metadata](https://huggingface.co/bartowski/Qwen_Qwen3.5-2B-GGUF/blob/7d26695454df6de5fbcce2e58681e62dae06ce43/Qwen_Qwen3.5-2B-Q4_K_M.gguf)

The existing D: Ollama `llama-server.exe` reported build `0b1bad14f`.
Pointing it at the bundled Vulkan DLL exposed the GTX 1060 as `Vulkan1`.
The server log verified **26/26 layers offloaded**, with a 1,259 MiB Vulkan
model buffer. The measurement used a fresh process, file SHA-256 verification
before launch, a 1,024-token context, one slot, a 96-token output cap, disabled
thinking and prompt caching, and authenticated loopback. No thinking tokens
were observed. A first startup used insufficient log verbosity to verify
offload. The rerun explicitly logged the offload count and device.

| Hardware and telemetry | Matched-prompt run |
| --- | ---: |
| Preload physical RAM available / commit available | 2,723 / 3,129 MiB |
| Preload GTX 1060 free VRAM | 6,029 MiB |
| Preload C: / D: free disk | 3.66 / 635.23 GiB |
| Process launch to ready | 5.61 s |
| First emitted content / finished response on first request | 5.56 / 7.08 s |
| Peak process working set / private commit | 1.83 / 2.16 GiB |
| Peak sampled total GPU memory used | 1,357 MiB |
| Lowest sampled physical RAM / commit headroom | 896 / 638 MiB |

The pinned study reused 12 residual intent probes, four evidence selections
and 10 controls. The final modes received the same prompts and explicit
required field names. Only schema mode constrained decoding. The local HTTP
process used the existing exact span, typed intent, offered-ID and rendering
validators. JSON with duplicate keys was rejected at the evaluation boundary.

| Result | Schema-constrained | Ordinary structured prompt |
| --- | ---: | ---: |
| Valid structured output | 16/16 | 14/16 |
| Exact typed intent plus exact reference span | 4/12 | 4/12 |
| Intent abstentions / validator rejections | 4 / 4 | 4 / 4 |
| Preferred passage selection / successful citation binding | 0/4 / 0/4 | 0/4 / 0/4 |
| Selection abstentions / validator rejections | 4 / 0 | 2 / 2 |
| Median generation speed after the first request | 69.6 tokens/s | 69.3 tokens/s |
| Warm first content token median / p95 | 0.53 / 3.84 s | 0.53 / 0.58 s |
| Warm response median / p95 | 1.06 / 4.39 s | 1.05 / 1.17 s |

Warm schema statistics exclude the first real request. Prompt mode followed
schema mode in the same process. These sample timings cannot isolate a mode
effect. The exact intent successes were one English and three mixed probes.
Both modes missed all Devanagari and Romanized probes. Errors included wrong
canonical entities and rewritten spans. The model received zero control
requests and the application abstained on all ten controls. The first prompt
diagnostic, before adding identical explicit field names to both modes,
selected the preferred citation on two of four constrained and three of four
ordinary prompts. Each returned citation bound to the exact offered passage.
Both selection counts fell to zero with the matched prompt, demonstrating
prompt sensitivity on this small previously inspected fixture.

## Evidence sufficiency and architecture decision

On the four no-answer wording variants, structurally eligible matches included
a sign heading in Nepali and unrelated prose about an asset filename. The
reference-only guard recognized the sign name alone but missed a bare sign
name followed by a general sign term such as `राशि`. The narrow fix adds the
existing sign-topic vocabulary to general-sign label recognition. It does
not add fixture-specific words or a prose relevance heuristic.

The real E5 archive replay kept every ranked list and ranking metric identical.
Three canonical, cosine and RRF selections moved from the bare heading to
the unrelated prose. Those methods still abstained on 0/4 no-answer cases.
Original-question keyword moved from 1/4 to 2/4 correct abstentions. Relevant
citation counts and answerable coverage were identical between replays. The
existing reviewed explanation-purpose gate on `parts-v1` withholds unattested
passages. Prior replay showed the coverage cost when that gate was applied to
this unattested fixture. Review the exact passage and typed explanatory
purpose before relying on it for a response. Structural eligibility and model
confidence cannot establish the prose's relevance. [Evidence adequacy and purpose replay](evidence-adequacy-18.3.1.md#reviewed-explanation-purpose)

Use the existing Assistant with canonical keyword ranking, trusted entity and
chart resolution, verified applicability and reviewed evidence, and exact
citation rendering. Keep the sparse classifier and Qwen as offline research
tools. The smallest promising improvement is independently reviewing and
expanding the public-general deterministic subject and span tests. Retain
semantic retrieval as comparison evidence under the original thresholds.

## Reproduction

The files under `D:\DevCache\Kundali\local-ai-phase2` include `classifier.json`,
`qwen-final/results.json`, `qwen-final/llama-server.log`, and
`retrieval-after-label-fix/results.json`. The diagnostic startup and first
prompt trial remain in `qwen` and `qwen-vulkan`. Phase 1 inputs and evidence
remain in their original directories. The local benchmark uses the synthetic
fixture only and never initializes the hosted study ledger.

Verification passed 188 focused tests, Ruff and mypy. The regression checks
exercise residual scope, exact span binding, selection IDs, citation binding,
duplicate JSON fields and the bilingual sign-heading boundary.

```powershell
Set-Location D:\SYP\Kundali
. .\scripts\env.ps1
& .\scripts\acquire-local-qwen.ps1 -VerifyOnly
Set-Location backend
.\.venv\Scripts\python.exe -B -m app.ai.diagnose_local_intent --phase1-results 'D:\DevCache\Kundali\local-ai-phase1\intent\intent-results.json' --output 'D:\DevCache\Kundali\local-ai-phase2\classifier-replay.json'
.\.venv\Scripts\python.exe -B -m app.ai.evaluate_local_qwen --output 'D:\DevCache\Kundali\local-ai-phase2\qwen-replay'
$vectors = 'D:\DevCache\Kundali\local-ai-phase1\e5\vectors.json'
$digest = (Get-FileHash -LiteralPath $vectors -Algorithm SHA256).Hash.ToLowerInvariant()
.\.venv\Scripts\python.exe -B -m app.ai.evaluate_hybrid --partition evaluation --local-e5 --vectors $vectors --vectors-sha256 $digest --output 'D:\DevCache\Kundali\local-ai-phase2\retrieval-replay'
```

The bundled runtime is started only for the run and stopped on exit. It is
configured for a D: temporary path and localhost authentication. The runner
checks preflight VRAM and RAM, then stops its own process if two consecutive
samples show less than 256 MiB of either physical or commit headroom. On a
fresh checkout, use the acquisition script without `-VerifyOnly` for the
single checksum-pinned GGUF download.
