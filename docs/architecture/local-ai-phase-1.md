# Local AI and multilingual intent pilot

Phase 1, 11 December 2026. The source checkout started at
`57f53030ae16c01a516345ac65bf23120e2f298d`. This pilot ran the pinned retrieval
comparison with real CPU embeddings and trained six sparse intent baselines on
a new synthetic development set. Canonical keyword led the retrieval
comparison. The classifier thresholds yielded little usable coverage. Both
experiments are callable as offline evaluation commands only.

## Existing pipeline

`question_options` and `resolve_intent` normalize and match bounded aliases
and grammar, separate general from chart-scoped requests, resolve exact
entities, and bind personal targets to authorized placements or active Dasha
evidence. The eight applicability topics are general planet, sign and house,
planet in house, planet in sign, Nakshatra, Pada and Dasha. Ambiguity and
unsupported requests produce explicit local dispositions. The chat service
applies input safety and ownership checks, ranks the eligible corpus, validates
grounding, and rechecks the selected citation and release before returning it.
The optional pgvector path uses checksum-matched 384-value vectors in a
compatible named build. The offline evaluator ranks one eligibility-filtered
pool and uses the current selector for every method. It loads synthetic fixture
rows in process using SQLite memory. This run used no database service or
external inference endpoint. [Chat contract](grounded-chat-api.md) ·
[Embedding contract](knowledge-embeddings.md) ·
[Retrieval protocol](knowledge-retrieval-evaluation.md)

The frozen 284-query baseline has 132 development and 152 earlier held-out
queries across 71 families. Both partitions serve as historical regression
evidence. The 60-query multilingual retrieval fixture and 52-query hybrid
fixture have distinct purposes. The hosted studies used nine initial probes
and then 12 intent probes, four evidence probes and ten local controls. The
recorded intent screens informed provisional operation-specific routing, and
the evidence screens did not establish consistent selection quality. The
separate 24-case combined holdout retains its intended qualification role.
The classifier used historical question text solely for overlap checks. Training and
calibration used the new fixture exclusively. The historical reports, dispatch
ledgers, and editorial preparation for 17 bilingual passage pairs are intact.
Publishing or using any passage in an approved collection still requires the
applicable contribution, translation, rights and reviewer decisions.
[Evaluation history](ai-evaluation-methodology.md#hosted-study-closure) ·
[Bilingual review packet](assistant-knowledge-review.md)

## Machine and runtime

| Resource | Measured |
| --- | --- |
| CPU | Core i7-8750H, 6 physical cores, 12 logical processors. Windows reported SSE2, SSE3, SSSE3, SSE4.1, SSE4.2, AVX and AVX2. AVX-512F was unavailable. The one-second CPU utilization sample was 6.1%. |
| Memory | 8 GiB physically installed. Windows reported 7.85 GiB visible, 0.95 GiB available and 87% memory load at the audit snapshot. |
| GPU | GeForce GTX 1060, compute capability 6.1, NVIDIA driver 582.53. `nvidia-smi` reported 6,144 MiB total, 5,988 MiB free, 42 MiB used and 0% GPU utilization in the queried WDDM snapshot. |
| Graphics and compute | `vulkaninfo` enumerated the GTX 1060 with Vulkan API 1.4.312 and the UHD Graphics 630 with Vulkan API 1.3.215. The loader reported a layer manifest warning. `nvidia-smi` advertised CUDA 13.0 driver capability. No `nvcc` was found on `PATH`. |
| Free disk | C: 3.68 GiB and D: 637.13 GiB at the audit snapshot. |
| Project Python | 3.12.10, PyTorch 2.14.1, Sentence Transformers 6.1.0, Transformers 5.19.0, scikit-learn 1.9.1, NumPy 2.5.3 and joblib 1.6.0. The venv had no ONNX, ONNX Runtime or `llama-cpp-python` distribution. |
| Local inference and caches | The existing D: Ollama installation includes a bundled `llama-server.exe` and Vulkan and CUDA 12 backend libraries. Its configured model store was empty. The configured Hugging Face cache was empty before acquisition. The inspected C: Hugging Face cache contained unrelated BERT NER and OPUS-MT entries. |

Windows processor-topology, feature, memory and CPU-time APIs provided the host
statistics. `nvidia-smi` and `vulkaninfo` provided the device measurements.
The audit sampled the running desktop without closing applications.

## E5 retrieval

The acquisition verified six ordinary files against pinned Git blob IDs and
the tokenizer JSON and safetensors weights against pinned LFS SHA-256 digests.
All eight files totaled **487,726,239 bytes** (465.13 MiB), including
470,641,600 bytes of weights. The pinned MIT release is
`intfloat/multilingual-e5-small@0a68dcd3dad5b4962a78daa930087728292b241d`.
[Pinned revision and license](https://huggingface.co/intfloat/multilingual-e5-small/tree/0a68dcd3dad5b4962a78daa930087728292b241d)

CPU inference used two threads, passage batches of two, and single-query
encoding. Each prefixed input was checked with truncation disabled, including
special tokens, before inference. The longest input used 27 of 512 tokens.
All 39 `passage: ` inputs and 24 `query: ` inputs yielded finite 384-dimensional
unit vectors. The process peaked at **1.16 GiB working set** and **1.90 GiB
private commit**. In the measured fresh process, runtime imports took 110.82 s,
model construction and weight loading took 18.01 s, and passage encoding took
6.90 s. Warm single-query median/p95 were **23.37/28.57 ms**. This measures a
single launch on the running Windows desktop with uncontrolled OS disk-cache
state. The initial memory snapshot and process peaks were taken at different
times. All model loading and inference used local paths with offline mode and
remote code disabled.

The pinned evaluation slice has 28 questions, including 20 positive oracle
ranking rows across five families. The relevance grades and expected
dispositions are developer-authored. Citation selection counts grades 2 and 3
among proposed citations. Ranking metrics use the labelled typed target to
isolate ranking. The resolver independently matched 22/24 supported targets
and resolved 0/4 unsupported questions in this replay.

| Method | Recall@1 / @3 / @5 | nDCG@5 | MRR@5 | Relevant citations | Correct abstention on no-answer controls | Rank-only median / p95 |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| Original-question keyword | .050 / .167 / .283 | .172 | .288 | 5/15 | 1/4 | .121 / .173 ms |
| Canonical keyword | .133 / .467 / .867 | .633 | .700 | 16/24 | 0/4 | .110 / .165 ms |
| E5 cosine | .017 / .133 / .483 | .228 | .331 | 7/24 | 0/4 | .214 / .259 ms |
| Canonical keyword + E5 RRF | .067 / .300 / .650 | .388 | .500 | 13/24 | 0/4 | .390 / .500 ms |

All methods rejected all four unsupported prompts. Every method had zero
applicability violations, publication leaks and evaluation failures. The
four no-answer prompts have structurally eligible but irrelevant passages.
Both vector methods selected irrelevant material on all four. Hybrid lost
0.067 Recall@1, 0.217 Recall@5 and 0.246 nDCG@5 against canonical. Its paired
family-bootstrap nDCG@5 difference had a descriptive 95% interval of
[-0.392, -0.103]. Hybrid nDCG@5 was lower in all four language groups, with
the largest loss for Romanized Nepali (.315 versus .633). The result misses
the frozen gain and allowable-loss thresholds as well as the independent
sample-size requirement. Rank-only timing excludes encoding, runtime database
lookup and end-to-end service work. The separate warm encoding clock cannot
establish the end-to-end p95 budget. [Existing acceptance thresholds](knowledge-retrieval-evaluation.md#criteria-for-a-future-activation-decision)

## Custom intent classification

The [development fixture](../../backend/tests/fixtures/intent-development-v1.json)
contains 160 newly authored questions in 40 paraphrase families. There are 16
questions for each of the eight typed topics and for each of ambiguity and
unsupported requests. Each class has four families, each with English,
Devanagari Nepali, Romanized Nepali and mixed English–Nepali. The examples
include personal versus general wordings, explicit placement assertions,
unfamiliar wording and romanization, missing context, unclear subjects,
unsupported chart operations and requests for private information. Personal
labels bind to a single synthetic chart context. Real chart diversity,
conversational follow-ups and independently authored labels remain gaps.

The Pydantic schema records dataset-level provenance and review status, then
family ID, intent, optional synthetic context, exact typed target and one
wording for each language style. The target carries the canonical entity or
placement and is empty on ambiguity and unsupported controls. The runner
checks for exact normalized overlap and character similarity of 0.90 or
more across families and against 468 historical query strings. This screen
catches very similar surface forms. Semantic equivalents and translation
families still require human review. No benchmark inputs enter the feature
matrix. The new fixture remains development-only and has developer labels.

Linear SVM and logistic regression used character TF-IDF n-grams (2–5), word
TF-IDF n-grams (1–2), and their sparse union. Four stratified outer folds each
held out one whole family per class. Inner group folds fit sigmoid calibration
and selected a confidence cutoff with zero accepted control labels and at
least 90% intent accuracy among accepted inner examples. If no tested
threshold qualified, that fold abstained on every prediction. Preprocessing
and fitting occurred within each training split. English, Devanagari Nepali,
Romanized Nepali and mixed wording never split a family. Each outer train fold
had three families per class, and the smallest calibration fits had one.
These sample sizes support a feasibility diagnostic with unstable thresholds.

| Model | Intent accuracy | Macro-F1 | Classifier accepted | Exact typed targets after local checks, before / after threshold | Median / p95 |
| --- | ---: | ---: | ---: | ---: | --- |
| SVM, character | 42.50% | .395 | 3/160 | 2/128 / 1/128 | 1.95 / 2.18 ms |
| SVM, word | 29.38% | .258 | 0/160 | 2/128 / 0/128 | 1.80 / 2.15 ms |
| SVM, combined | 37.50% | .342 | 0/160 | 2/128 / 0/128 | 2.94 / 3.49 ms |
| Logistic, character | 45.00% | .417 | 2/160 | 2/128 / 0/128 | 1.84 / 2.26 ms |
| Logistic, word | 30.00% | .266 | 0/160 | 2/128 / 0/128 | 1.63 / 1.85 ms |
| Logistic, combined | 43.75% | .389 | 0/160 | 2/128 / 0/128 | 3.07 / 4.41 ms |

Character logistic accuracy was 50.0% English, 40.0% Devanagari Nepali, 40.0%
Romanized Nepali and 50.0% mixed. Its five-bin top-label ECE was 0.068 and
multiclass Brier score was 0.686. The character SVM's corresponding numbers
were 0.058 and 0.693. In-memory uncompressed artifact sizes across all folds
and configurations ranged from 159,704 to 1,148,344 bytes. The full JSON
contains each configuration's confusion matrix, per-class precision and
recall, language scores, calibration bins, cutoffs and per-case results.
All configurations abstained on all 32 controls under the inner thresholds.
With at most three accepted predictions per configuration, this measures very
low coverage. It gives little evidence about reliability at usable coverage.

The deterministic resolver matched 21/160 intent labels and 5/128 exact typed
targets on this deliberately difficult new wording. That baseline is specific
to this fixture. The offline conjunction counts a typed hit only when safety
allows the request, the existing resolver independently returns the exact
target, and the predicted topic agrees. A future candidate can propose an
intent category for a residual public-general request after deterministic
resolution. The existing exact entity/span checks and typed applicability
rules must confirm the category and target. Suggested personal or chart-scoped
categories cannot authorize evidence loading or replace owner/current-snapshot
checks, and an ambiguous entity or unsupported target still requires local
abstention. No current serving entry point calls the experiment.

## Local generator compatibility

For a separately authorized Qwen3.5-2B Q4_K_M GGUF smoke test, start with a
pinned llama.cpp Windows x64 Vulkan build with Qwen3.5 support, one text-only
request and a 1,024-token context. Consider 2,048 tokens only after measuring
peak VRAM and CPU memory at 1,024. Record prompt and response latency, GPU
offload, KV/cache usage and structured-response validity. Compare a CPU-only
run to diagnose backend failures. A CUDA alternative needs a CUDA 12.x build
with Pascal `sm_61` kernels and a compatible runtime. CUDA Toolkit 13 removed
offline compilation and library support for Pascal. The reported 13.0 driver
API alone cannot establish compatibility. Device enumeration was verified.
Model loading and backend kernels remain untested. Phase 1 involved metadata
and installed-file inspection for the generator, with no runtime or GGUF
download. [llama.cpp Qwen3.5 support](https://github.com/ggml-org/llama.cpp/actions/runs/21860198246) ·
[llama.cpp build guidance](https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md) ·
[NVIDIA CUDA release notes](https://docs.nvidia.com/cuda/archive/13.0.2/cuda-toolkit-release-notes/index.html)

## Reproduction and review

Use a fresh D: output directory and the existing project venv with the
packages listed above. Set the cache environment before starting Python.
The acquisition script defaults to pinned retrieval. `-VerifyOnly` checks the
local snapshot without networking. The first evaluator invocation creates a
fresh manifest using only its existing synthetic fixture.

```powershell
Set-Location D:\SYP\Kundali
. .\scripts\env.ps1
& .\scripts\acquire-local-e5.ps1 -VerifyOnly
$phaseDirectory = 'D:\DevCache\Kundali\local-ai-phase1-replay'
New-Item -ItemType Directory -Path $phaseDirectory
$model = 'D:\DevCache\Kundali\models\multilingual-e5-small\0a68dcd3dad5b4962a78daa930087728292b241d'
$manifestDigest = '4cbfe8a15a66ae745012c8c54fd2eda4faaca97dc9ec97779513d254c411c559'
Set-Location backend
.\.venv\Scripts\python.exe -B -m app.ai.evaluate_hybrid --partition evaluation --local-e5 --output "$phaseDirectory\manifest"
.\.venv\Scripts\python.exe -B -m app.ai.encode_local_e5 --manifest "$phaseDirectory\manifest\vectors-input.json" --manifest-sha256 $manifestDigest --model $model --output "$phaseDirectory\e5"
$archive = "$phaseDirectory\e5\vectors.json"
$archiveDigest = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant()
.\.venv\Scripts\python.exe -B -m app.ai.evaluate_hybrid --partition evaluation --local-e5 --vectors $archive --vectors-sha256 $archiveDigest --output "$phaseDirectory\retrieval"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
.\.venv\Scripts\python.exe -B -m app.ai.evaluate_local_intent --output "$phaseDirectory\intent"
```

The measured run used the prepared manifest with the same checksum. Its
vector archive SHA-256 was
`f8042dcfd32872468fde0e71b9b343758d34876fda22160eed76b53d71d1d40b`.
Run evidence lives under `D:\DevCache\Kundali\local-ai-phase1` and includes
`e5/encoding.json`, `retrieval/results.json`, `retrieval/review.csv`,
`intent/intent-results.json` and `intent/intent-review.csv`. The intent sheet
samples one complete family per class and omits model predictions and gold
labels. Ask bilingual reviewers to label the intended topic and canonical
entity or target, judge naturalness and family grouping, and flag missing
context. Record separate independent judgements, then adjudicate differences
with the domain reviewer. Keep the original benchmark labels and pins.

Verification passed 200 focused tests, Ruff lint and format, and mypy for
both evaluation modules. The test run exposed a stale synthetic chart fixture
missing its required engine version. Supplying the current engine version
restored that test's intended placement and Dasha assertions.

The next milestone is independent data qualification. Review the 40 sampled
questions, add distinct families and varied synthetic chart contexts for weak
classes, and collect learning curves before scaling toward 1,000–2,000
examples. Freeze a separately authored, group-disjoint test and its labels
before any tuning. For retrieval, build an independently judged comparison
with at least 20 relevant held-out families and 15 judged questions per input
style, using the existing relevance and eligibility rubric. Re-evaluate
against the original thresholds and current keyword baseline before any
activation decision.
