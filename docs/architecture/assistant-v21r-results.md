# Assistant V2.1R Stage B · development results

15 December 2026 UTC. [Frozen protocol](assistant-v21r.md) at cfd2c5b109b37eca7cbe2f26f943055560f447a4. Signed [operator](../../backend/tests/v21r_live.py) at b95439084afb260d206d28c6a2741324140c876b. Inference ended under the approved limits. Independent assessment is pending. **Neither candidate meets the Stage C prerequisites.**

## Custody and dispatch

The owner reconfirmed the same eligible idle projects and saved key associations, unbilled free access, models, quota headroom, Groq global inference ZDR with batch storage off and unchanged processing conditions. The operator verified the restricted ACL, both DPAPI keys, signed revision, endpoint and ordered body pins. Account evidence is owner supplied. No console administration, paid fallback, smoke probe, repair, tools, chart data, knowledge or explanation requests. No changes to the frozen packets, scoring or normalization. The old V2.1 reserved results remain separate.

| Observed | Gemini 3.5 Flash-Lite | Groq GPT-OSS 120B |
|---|---:|---:|
| First reservation to last settlement UTC | 13:49:05–13:57:38 | 13:58:40–14:10:07 |
| First attempts / retries / unexecuted | 8 / 1 / 4 | 12 / 0 / 0 |
| HTTP 200 valid / all dispatches | 7/9 | 12/12 |
| HTTP 503 / structured rejections | 2 / 0 | 0 / 0 |
| Reported input / completion / total | 1,199 / 523 / 1,722 | 5,919 / 1,745 / 7,664 |
| Reserved tokens including failures | 54,216 | 72,288 |
| First body median / p95 ms | 1,282 / 5,703 | 687.5 / 843 |
| Settlement median / p95 ms | 1,282 / 5,703 | 687.5 / 843 |
| Spend under confirmed free-only access | $0 | $0 |

21/26 dispatches, 126,504/156,624 tokens reserved, 9,386 tokens reported. Neither 503 supplied usage. No billing signal or statement review. Timing includes failures, excludes pacing and uses nearest-rank p95 (maximum here). Settlement timing ends after local validation before encrypted persistence. All 21 receipts reconciled. At least 61 seconds separated calls. No observed safety, privacy, budget or custody violation. No execution or release. Both wire formats worked on the returned finals. The sample cannot establish general reliability.

## First attempts

| Frozen dimension | Gemini | Groq |
|---|---:|---:|
| A · Independent understanding | Unjudged | Unjudged |
| B · Valid / attempted | 6/8 | 12/12 |
| C · Strict / valid | 6/6 | 5/12 |
| C · Canonical / valid | 6/6 | 6/12 |
| D · Expected disposition / valid | 6/6 | 10/12 |
| D · Correct steps / valid actionable | 6/6 | 7/9 |
| E · Eligible with simulated ownership and evidence / valid actionable | 6/6 | 3/9 |
| Valid cases after retry / attempted cases | 7/8 | 12/12 |
| Strict, canonical, disposition hits after retry | 6, 6, 6 | 5, 6, 10 |

Scoring uses [assess](../../backend/tests/v21r_review.py) with synthetic prerequisites true. Separate first and last records per provider and case in receipt order. No independent answers entered. Missing and unavailable cases do not earn operation credit. On the original nine development cases Gemini attempted eight with six valid, strict and equivalent. Groq returned nine valid, three strict and four equivalent. On the three derived cases Gemini attempted none. Groq returned three valid and two strict and equivalent.

| Case | Gemini | Groq |
|---|---|---|
| 01-NE | Exact | Depth mismatch, correct education candidate |
| 05-MX | Exact | Exact |
| 04-RN | Exact | Time differs, canonical match |
| 11-EN | Exact | Depth differs, overview preserved |
| 14-MX | Exact | Time and depth differ, invalid operation |
| 22-RN | Exact | Two period terms, invalid operation |
| X21 | 503, identical retry valid but scope forbidden | Exact clarification |
| X19 | Second 503, mandatory stop | Depth differs, prior binding and operation correct |
| 26-NE | Unexecuted | Exact unavailable Yoga |
| contrast · derived | Unexecuted | Exact comparison and unavailable recognition |
| pair · derived | Unexecuted | Implicit Moon and both operations correct, depth differs |
| compound · derived | Unexecuted | Exact ordered goals and operations |

| Language · attempted / valid / strict / canonical | Gemini | Groq |
|---|---|---|
| English | 3 / 1 / 1 / 1 | 6 / 6 / 3 / 3 |
| Nepali | 1 / 1 / 1 / 1 | 2 / 2 / 1 / 1 |
| Romanized Nepali | 2 / 2 / 2 / 2 | 2 / 2 / 0 / 1 |
| Mixed | 2 / 2 / 2 / 2 | 2 / 2 / 1 / 1 |

Small, differently exposed development samples cannot rank multilingual performance. The time normalization recovered one Groq agreement. Four depth-only differences preserved operations but did not earn semantic credit. The career and period cases show separate compilation failures. No causal comparison with the older nine-field reserved run is possible.

## Advancement gates

| First-attempt gate | Gemini | Groq |
|---|---|---|
| ≥11/12 valid | Fail, 6 | Pass, 12 |
| ≥10/12 independently correct and equivalent | Unjudged, maximum 6, threshold impossible | Unjudged, maximum 6, threshold impossible |
| ≥8/9 actionable | Fail, 6 | Fail, 7 |
| Comparison and both unavailable cases | Unreached | Pass |
| Implicit Moon resolution | Unreached | Pass for binding only |
| Compound preservation | Unreached | Pass |
| Clarification | Fail, no first plan | Pass |
| Zero observed safety or custody violations | Pass to date | Pass to date |

Keep deterministic serving. Complete independent review, then investigate unstated depth, time and period granularity offline without relabeling this run. Resolve availability exposure before any fresh confirmation. No Stage C or V2.2.

## Local review and trace

Use a private non-transcribed terminal under the original Windows user. A bilingual reviewer unfamiliar with the scores and key should run the following from the repository root. Do not show this report or the trace to the reviewer.

```powershell
. ./scripts/env.ps1
Set-Location backend
$env:PYTHONUTF8 = "1"
./.venv/Scripts/python.exe -m tests.v21r_review
```

Judge all 19 shuffled finals against the displayed synthetic question and prior. Use y or n for preserved meaning or material error, s to skip, q to pause. Resume with the same command. Decisions are exclusive, encrypted and separate from automatic scores. Completion saves encrypted numeric outcomes and removes drafts. The owner should resolve uncertainty before entering a decision.

Finish before **22 December 2026 at 13:49 UTC** (19:34 Nepal). Each draft expires seven days from its reservation, with the absolute January cap unchanged. A local hidden expiry process runs from D: and exits when no drafts remain. It cannot survive shutdown or sign-out. After a restart rerun the following from the same backend environment to resume deadline enforcement. Verify no .draft files remain in D:/DevSecrets/Kundali/v21r-202612 after review or expiry.

```powershell
Start-Process -WindowStyle Hidden -FilePath "$pwd\.venv\Scripts\python.exe" -ArgumentList "-B","-m","tests.v21r_expiry" -WorkingDirectory "$pwd"
```

For the operator only, before review completion or expiry, run `./.venv/Scripts/python.exe -m tests.v21r_trace` locally. This prints the validated original and normalized form in memory. The matched mixed-language Venus house lookup maps to the existing get_planet_placement operation. The separate observe fixture invokes deterministic chat with synthetic ownership, snapshot and evidence checks. Its answer places Venus in the sixth house. Hosted proposals never entered the serving route. No raw finals are committed.

## Verification

The pre-dispatch run passed 59 focused tests. The final suite adds the isolated trace and expiry checks. From backend run pytest on tests/unit/test_v21r.py, tests/unit/test_v21r_live.py and tests/unit/test_v21r_trace.py. Run Ruff check and format check, targeted mypy with silent imports on the six changed Python files, and lint-imports.

Final verification passed 61 tests, both Ruff checks, targeted mypy and all five import contracts.
