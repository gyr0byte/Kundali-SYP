# Phase 7.3 · Expanded corpus retrieval

13 December 2026 · Windows · baseline `0a2aade8e93fae74a11366ff6950186480811dae`

## What was measured

The [Phase 7.2 inventory](assistant-connected-qualification.md) contained **163 distinct rules**, each with one English and one Nepali passage. For each supported target the entire ranking problem was ordering two translations. No method could find another interpretation of the same rule. This limits what a higher first-rank score means.

The protected snapshot covers 20 active tier 2/3 releases, 326 approved revisions and 326 distinct active display approvals with explanation purpose. The pairs cover 9 general planets, 12 signs, 12 houses, 30 planet-house placements, 32 planet-sign placements, 33 dignity rules, 25 Moon nakshatras, one pada and 9 Mahadashas. Later Ketu falls outside the opening lesson. These are traditional descriptions with limited prerequisites, without full strength or combined outcome verification.

* Corpus SHA-256 `56a656b8c459db36932b74daef2da6eaa1f4f16e49304abc572c0eaae840b251`.
* Frozen study SHA-256 `5bf6b43d5d8f833d13956a1d15a7e9ea4d6c71bf2d5ed508aaec47b6db48e4b5`.
* Readback used the restricted runtime login over verified loopback TLS with read-only server and connection defaults and explicit repeatable-read read-only transactions. The fingerprint uses repository canonical JSON over the three knowledge tables in PostgreSQL JSONB text order, excluding actor fields ending in `_by`. Approval IDs, versions, rights, reviews, locators, text digests and rules remain bound. Profile and snapshot checks returned only counts and hashes from PostgreSQL.

### Frozen design

One developer-authored question per family in English, Devanagari Nepali, Romanized Nepali and mixed input. Output was English for English and Nepali otherwise. One wording overlapping the repository was replaced before scoring. No tuning or independent judgments. The private worksheets retain blank fields for two independent reviews and adjudication. Historical publication feedback does not judge these rankings.

| Group | Families | Answerable prompts / targets |
| --- | --- | ---: |
| General | Saturn symbolism, tenth house themes | 8 / 8 |
| Placement | Moon house, Sun sign following a Moon sign explanation, Moon nakshatra | 12 / 12 |
| Advanced | Natal overview (Moon sign and star), dignity (Sun and Mercury), current periods (Sun MD) | 12 / 20 |
| Exclusion | Saturn in house one absent, foreign chart, later Ketu, both tenth-house releases withdrawn in memory | 0 / 0 |

Three newly calculated synthetic charts use the first three [Phase 2 input times](../../backend/tests/fixtures/phase2-synthetic-charts.json), all treated as exact for this study, including the first. Default calculation settings, Kathmandu and lookup at 12:00 UTC on 13 December 2026 are frozen. No stored chart payload was exported.

Oracle supplies the typed rule. Routed replay uses screening, request scope, overview, follow-up, clause resolution and deterministic tool execution with precomputed synthetic facts. It captures searches at the retrieval boundary, then ranks and runs the local selector. Ownership is simulated before access. No HTTP, database latency, external recovery, generation or final answer validation is measured.

Before scoring, both permitted languages enter the same pool under the serving fallback policy. The replay checks exact approval ID, text and version, rights, explanation binding, target, passage condition, length and reference-only exclusions. The selector prefers the requested language. A direct requested-language explanation earns 2, a useful approved translation earns 1 and irrelevant evidence earns 0. Forbidden rows stay outside grading. All positive pools had both translations. Thus these labels mostly measure language preference. An alternative judgment treating translations as equally direct would erase first-position hit differences.

M orders by tier and citation ID. K uses the serving canonical target, Unicode token overlap, tier and ID via `rank_keyword`. E uses exact normalized E5 cosine. H uses unchanged equal-weight [RRF](knowledge-retrieval-evaluation.md) with constant 60, depth 20 and five outputs. Serving cap six and scan bound 24 cannot truncate a two-row pool. Earlier sparse, hosted and small E5 studies used different fixtures. This replay uses the offline rankers, without building a pgvector index or testing the optional SQL tier bonus.

Compute direct recall and first direct reciprocal rank at depth five against grade 2, and nDCG with exponential gains against both grades. Average target scores within each prompt, then average prompts. Missing routes score zero. Exclusions are scored separately. Citation precision counts relevant selector picks over picks, coverage counts targets with relevant picks over requested targets, and abstention counts prompts with no pick.

## Results

**Retain canonical serving and keep semantic retrieval experimental (B).** Metadata, canonical and RRF produced identical scores in every slice. Canonical terms also appear in the typed identifiers of each translation. When the two lists disagree, equal RRF scores revert to tier and citation ID. In these pools that put English first. The selector still returned Nepali on every resolved Nepali-output request.

Each triple is **direct Recall@1 / nDCG@5 / direct MRR@5**. Direct Recall@3 and @5 both equal 1 for every oracle slice and the routed hit fraction for every routed slice. The hit column also gives routed prompt coverage. Exclusions never enter these metrics.

| Slice | Oracle M/K/H | Oracle E | Routed M/K/H | Routed E | Hits | Selected / targets |
| --- | --- | --- | --- | --- | ---: | ---: |
| All positives | .250/.848/.625 | .703/.940/.852 | .188/.436/.344 | .391/.478/.445 | 16/32 | 19/40 |
| English | 1/1/1 | 1/1/1 | .750/.750/.750 | .750/.750/.750 | 6/8 | 8/10 |
| Nepali | 0/.797/.500 | .875/.975/.938 | 0/.398/.250 | .438/.487/.469 | 4/8 | 5/10 |
| Romanized | 0/.797/.500 | .562/.911/.781 | 0/.299/.188 | .250/.350/.312 | 3/8 | 3/10 |
| Mixed | 0/.797/.500 | .375/.873/.688 | 0/.299/.188 | .125/.324/.250 | 3/8 | 3/10 |
| General | .250/.848/.625 | .750/.949/.875 | .125/.225/.188 | .125/.225/.188 | 2/8 | 2/8 |
| Placement | .250/.848/.625 | .833/.966/.917 | .167/.499/.375 | .583/.583/.583 | 7/12 | 7/12 |
| Advanced | .250/.848/.625 | .542/.907/.771 | .250/.516/.417 | .375/.541/.479 | 7/12 | 10/20 |

Per method, oracle precision and coverage were 40/40 with 0/32 false abstentions. Routed precision was 19/19, coverage 19/40 and false abstentions 16/32. All picks in each slice were direct. Correct abstention was 16/16 in each layer, 4/4 per language and 4/4 per exclusion family. **Zero forbidden disclosures, inapplicable selections, approval, publication or rights violations** across 384 replay observations. These are repeated measurements of 48 questions.

* All 16 positive misses returned unsupported vocabulary before ranking. The English Saturn symbolism paraphrase and polite mixed natal summary failed despite available evidence. All four contextual Sun substitutions and all current-period overviews resolved. No observed wrong entity, context substitution, restrictive filter loss on positive targets or final language mismatch. Raw language ordering errors did occur, including E5 on mixed input. Reviewers may dispute the preferred locale or fallback grade.
* Of the exclusions, four failed ownership first. Six stopped at vocabulary screening. Two routed to the absent Saturn rule, one to later Ketu and three to withdrawn evidence. Oracle checks exercised the underlying exclusions independently of wording. Additional in-memory tests altered editorial state, withdrawal, rights, revocation, approval identity, purpose, source version and text across all 326 rows. Unknown and contradicted Moon facts also withheld evidence.
* The private review packet contains 80 candidate assessments and 16 control decisions. The disagreement subset has 44 rows from 17 prompts. No independent assessments have been received. Prior publication acceptance carries no ranking grade.

### Uncertainty and adoption

Paired family means, 2,000 percentile bootstrap draws with seed 183 over eight positive families, keeping all four variants together. E minus K descriptive 95% intervals follow.

| Layer | Recall@1 difference | nDCG@5 difference | Recall@5 difference |
| --- | --- | --- | --- |
| Oracle | +.453 [.344, .563] | +.092 [.070, .114] | 0 [0, 0] |
| Routed | +.203 [.063, .375] | +.041 [.013, .076] | 0 [0, 0] |

M and H differences and interval endpoints were all zero. E cleared the numerical +.05 Recall@1 and +.03 nDCG thresholds with positive lower nDCG bounds, no Recall@5 loss (allowance .01) and no language nDCG loss (allowance .03). H missed both improvement thresholds. Neither changed a selected citation or abstention.

**Neither passes the [full gates](knowledge-retrieval-evaluation.md).** Only 8 of 20 required positive families and 12 of 15 questions per form even counting controls, with no independent adjudication. The small sample and wide routed intervals are inconclusive for broader use. The replay preserved eligibility and fits the additional 250 ms p95 budget locally. Representative service timing, repeatability across launches, full adversarial grounding, timed fail-closed fallback, spend and operator approval remain unqualified for activation.

### Cost

Median / nearest-rank p95 in milliseconds. Single sequential desktop replay. Filter and total use all 48 prompts per row. Rank and encoding use only prompts with candidates (32 oracle, 16 routed). A single query vector serves both targets on a multi-target prompt. Total includes routing or target construction, in-memory metadata checks, encoding when applicable, vector lookup, ordering and selection. Metadata order is included in filtering. Empty routes make the routed median low.

| Layer | Method | Filter | Query | Rank | Total | Total on hits |
| --- | --- | --- | --- | --- | --- | --- |
| Oracle | M | .747/1.633 | — | <.001/.001 | 1.004/2.062 | 1.076/2.112 |
| Oracle | K | .753/1.556 | — | .120/.230 | 1.120/2.254 | 1.164/2.286 |
| Oracle | E | .967/3.291 | 19.034/29.698 | .141/.306 | 19.412/32.015 | 21.289/32.396 |
| Oracle | H | .903/1.911 | 18.314/24.533 | .304/.566 | 19.236/26.615 | 20.358/27.008 |
| Routed | M | <.001/1.573 | — | <.001/.001 | .868/6.757 | 5.397/6.998 |
| Routed | K | <.001/1.736 | — | .130/.265 | .876/7.740 | 5.776/7.898 |
| Routed | E | .001/1.968 | 17.127/29.092 | .078/.321 | 1.409/28.173 | 23.820/43.803 |
| Routed | H | .001/1.934 | 23.611/31.596 | .479/.617 | 1.318/39.439 | 30.904/43.056 |

The [historical MIT record](local-ai-phase-1.md) and all eight pinned file checks matched `intfloat/multilingual-e5-small@0a68dcd3dad5b4962a78daa930087728292b241d`. Local adaptation and reproduction were checked for each cleared source under the controlled academic scope. Offline safetensors, no remote code, two CPU threads, no GPU. Torch 2.14.1, Transformers 5.19.0, sentence-transformers 6.1.0. Prefixed exact text with `passage: ` or original question with `query: `, masked mean pooling and normalized 384-dimensional vectors. Maximum 77/512 tokens. No truncation.

Single setup samples excluded from totals were 197.77 s imports, 14.56 s loading, 20.82 s for 326 documents in batches of two. Setup consumed 57.67 CPU seconds. Process peak working set / commit rose from 147/129 MiB through K to 1,226/1,372 MiB through E/H. Process CPU seconds across both layers including scoring were .20/.22/2.53/2.53 for M/K/E/H. Other verification overlapped model work. No dedicated hardware isolation or per-family memory attribution. Vectors existed only in process memory.

## Replay and Phase 7.4 handover

The before and after ordered table hashes matched Phase 7.2, including all approval identities, digests, rights and states, 44 encrypted profiles and 44 chart snapshots. PostgreSQL stopped after each read. Only aggregate results belong in Git.

For authorized local reproduction use the protected Phase 7.3 directory on D: with the two pinned JSON inputs, private scripts and blank worksheets. From backend with the project interpreter and backend on PYTHONPATH, run the repository E5 verifier with `-VerifyOnly` from the root first. In a fresh protected copy with offline mode and telemetry disabled, run `score.py`, `report.py` and `verify.py` in order. No database required. Preserve the original results. The breakdown includes family and language timings. Focused retrieval, ranking, hybrid, interpretation conditions, adequacy, chart tools and conversation context tests passed (175).

Phase 7.4 should hold this commit's serving code fixed against the recorded corpus fingerprint. Use deterministic routing, authorized typed targets, approved explanation-only matches, canonical keyword scoring and the existing locale selector. Separate parser misses from absent rules and conditional exclusions before evaluating future transport. The [plan §9.3](../Kundali_Project_Plan.md#93-retrieval-strategy) vector ranking and tier boost remain unfulfilled in serving. Here vector ordering adds cost without improving citation coverage. Keep generation disabled for ordinary accounts. No external inference, ledger reopening, deployment or Phase 7.4 work. The historical generation review expiry remains **19 December 2026 at 23:59 Nepal time**.
