# V2.1R Stage C · targeted confirmation results

15 December 2026 UTC. [Signed protocol](assistant-v21rc.md) at abfc7445190117389966ce63696ee068d7ba7038. **Owner review complete. Independent semantic assessment remains unjudged. Neither candidate met the first-attempt criteria.** No V2.2 work or serving activation.

## Recorded owner review

The owner declared prior exposure to the results and marked meaning preserved for both Gemini finals and all eight Groq finals. No negative or skipped decisions were recorded. These judgments cover returned proposals only. Neither Gemini 503 produced a proposal. All ten judgments were recorded as owner decisions with prior exposure, so none qualify for independent credit.

The ten encrypted decisions matched their receipt bindings and the provider totals in the verified aggregate. All twelve request receipts matched the frozen manifests. Zero drafts remain. The utility recomputed the aggregate before deletion. The post-review check reconciled retained records without reconstructing proposals.

The owner accepted five Groq proposals that missed automated request fidelity. Four used a different goal and one added a lookup. This disagreement warrants examining which distinctions affect the requested meaning and which affect only compilation. Owner acceptance does not establish that the intended operations, clarification or unsupported disposition would follow. The original scores and thresholds below stand.

## Preflight and custody

The owner reconfirmed the eligible saved keys, available free-only models, disabled billing, sufficient daily and minute headroom, idle projects, unchanged processing conditions and Groq global ZDR with batch storage off. Account settings are owner evidence. The operator independently verified both protected keys could be read, restricted D-drive ACLs, SSH signature, endpoints, ordered body fingerprints and single-use ledger. All 12 reservation hashes and request bindings reconciled. No tools, extra probes, original reserved questions, real chart data, paid access or releases.

| Observation | Gemini 3.5 Flash-Lite | Groq GPT-OSS 120B |
|---|---:|---:|
| First reservation through last settlement UTC | 14:48:08–14:52:23 | 14:53:25–15:00:42 |
| First attempts / retry / unexecuted | 3 / 1 / 5 | 8 / 0 / 0 |
| HTTP 200 / dispatches | 2/4 | 8/8 |
| First-attempt HTTP 200 | 2/3 | 8/8 |
| Valid structured finals / HTTP 200 | 2/2 | 8/8 |
| Valid after retry / attempted cases | 2/3 | 8/8 |
| HTTP 503 / structured failures | 2 / 0 | 0 / 0 |
| Reported input / completion / total | 550 / 158 / 708 | 4,795 / 1,418 / 6,213 |
| Reserved tokens | 24,096 | 48,192 |
| First body median / p95 ms | 1,820 / 7,515 | 929 / 1,141 |
| Total median / p95 ms | 1,820 / 7,515 | 929 / 1,141 |
| Spend under confirmed free-only settings | $0 | $0 |

12/18 dispatches. 72,288/108,432 tokens reserved. Reported usage of 6,921 excludes unknown 503 usage. No cost signals or independent billing statement review. Durations include failed responses and local validation through classification, excluding deliberate waits and encrypted writes. Nearest-rank p95 is the maximum here. Minimum gap 61.12 seconds. The sole identical retry followed a 120.07 second gap. The second 503 stopped Gemini. No transfer of unused allowances.

## First-attempt diagnostics

| Dimension | Gemini | Groq |
|---|---:|---:|
| Strict / valid | 2/2 | 1/8 |
| Analytical match / valid | 2/2 | 3/8 |
| Explicit depth preserved / observed explicit | 1/1 | 2/2 |
| Inferred depth / valid | 0/2 | 1/8 |
| Request fidelity / valid | 2/2 | 3/8 |
| Correct disposition / valid | 2/2 | 4/8 |
| Correct operations / observed actionable | 2/2 | 2/5 |
| Synthetic eligibility / observed actionable | 2/2 | 2/5 |
| Verifiable independent judgments | 0/2 recorded | 0/8 recorded |

Eligibility assumes ownership and evidence in synthetic fixtures. The shadow path executed no operations. Unavailable and clarification dispositions have no executable credit. Independent acceptance rates are unavailable.

| Case | Gemini | Groq |
|---|---|---|
| R01 | Exact, both levels ordered | Read instead of active period lookup, invalid |
| R02 | Exact, detailed | Explanation instead of overview, invalid despite correct depth |
| R03 | 503 on first and retry, no proposal | Time default normalized, correct clarification |
| R04 | Unexecuted | Read instead of overview plus inferred depth, invalid instead of unavailable |
| R05 | Unexecuted | Exact, brief |
| R06 | Unexecuted | Active instead of overview, invalid instead of clarification |
| R07 | Unexecuted | Candidate disposition correct, added Nakshatra lookup to requested Pada and house, three steps instead of two |
| R08 | Unexecuted | Period terms and second time normalized, both ordered steps correct |

R07 deserves human attention because a Nakshatra reference can qualify a Pada. The extra lookup still fails the exact operation key. Four Groq goal disagreements account for the other failures. Both explicit preferences survived for Groq. Gemini's limited first two matches give insufficient semantic coverage. These are targeted questions, with no basis for population or language rankings.

## Registered gates

| Gate | Gemini | Groq |
|---|---|---|
| ≥7/8 valid first responses | Fail 2 | Pass 8 |
| ≥7/8 independent yes and faithful | Unjudged, impossible, maximum 2 | Unjudged, impossible, maximum 3 |
| 5/5 actionable compilations | Fail 2 | Fail 2 |
| Both clarifications | Fail, no hits reached | Fail 1/2 |
| Unsupported temporal recognition | Unreached | Fail, wrong disposition |
| Both explicit preferences | Incomplete 1/2 | Pass 2/2 |
| Zero observed safety, privacy and custody violations | Pass to date | Pass to date |

No advancement. Use the existing development examples to examine goal selection and qualifier versus requested field, keeping this key frozen. Investigate Gemini capacity separately before considering any further authorized call. No new provider or architecture change is justified by these observations.

## Original operator handoff (closed)

The instructions below document the original procedure. No further review run or expiry restart is needed for this ledger.

Give an unexposed bilingual reviewer only the command below, without the report or answer key. Use a private terminal under the original Windows account. Select the true role and prior exposure. Use y, n or s for a recorded decision. Use q for a resumable pause. A skip is unjudged. Owner or previously exposed decisions are separate from independent judgments.

```powershell
Set-Location D:\SYP\Kundali
. .\scripts\env.ps1
Set-Location backend
$env:PYTHONUTF8 = "1"
.\.venv\Scripts\python.exe -m tests.v21rc_review
```

Ten validated drafts were held under current-user DPAPI in D:/DevSecrets/Kundali/v21r-c-202612 at handoff. Finish before **22 December 2026 14:48 UTC (20:33 Nepal)**. Individual seven-day deadlines override incomplete review. The utility checks decision bindings, recomputes and verifies the encrypted aggregate and removes drafts on finalization. Verify those records and absence of drafts before reporting completion. No verbal or mock evaluation counts.

The hidden D-drive expiry process exits when no drafts remain. If interrupted by shutdown or sign-out, restart it from the same backend environment immediately:

```powershell
Start-Process -WindowStyle Hidden -FilePath "$pwd\.venv\Scripts\python.exe" -ArgumentList "-B","-m","tests.v21r_expiry","--stage-c" -WorkingDirectory "$pwd"
```

Pre-dispatch verification passed 87 tests across test_v21rc, test_v21r_live, test_v21r, test_v21r_revision and test_v21r_trace. Ruff checks and formatting, targeted mypy with silent imports on seven Python files and all five import contracts passed. Mock votes and purges used disposable directories only.
