# Phase 3.1 offline contract correction

13 December 2026 · Baseline `431a0f2` · Implementation `711efcf`

The [closed study](personalized-live-results.md) yielded 11 decodable
responses in 12 attempts. Only two reached assessment. The nine local
failures remain unexplained because the rejected responses were discarded.
The following comparison uses handwritten fixtures throughout.

## What failed

The old Python validator rejected Saṃhitā, Vimśottari, colons, semicolons,
question marks and line breaks. Its link detector also rejected the decimal
in 24.753918°. The provider schema exposed none of those rules. Ordinary
Nepali such as हुन्छ passed that text check but can still trigger a later
safety check. These reproductions establish application defects only.

The strict schema still requires an array of claims with string evidence
and text, forbids extra fields and allows an empty array for abstention.
The provider now sees the actual evidence keys and their count as the
array limit, up to three. Local validation checks membership and uniqueness
by key. JSON Schema uniqueness of whole objects would miss two different
texts using the same key. The prompt requires all conditions to fit or
the claim to be omitted. The longest English and Nepali examples used
304 and 231 characters respectively, so the 500-character bound remains.

Only candidate prose receives NFC normalization, LF or CRLF conversion
to spaces and trimming of outer ASCII spaces. Script, combining mark,
punctuation, identifier, link and instruction checks remain local. Approved
passages are untouched. Historical packet verification uses the original
prompt and schema. New request fingerprints are separate.

## Offline results

The [fixture set](../../backend/tests/fixtures/personalized-prose.json)
covers Sun symbolism, Moon sign, Nakshatra and Pada, Saturn in the third
house, Venus in Virgo and dignity, opening Ketu and active Sun Mahadasha.
Each language has four single-claim and two multi-claim responses.

| Language | Baseline claims | Corrected claims | Baseline complete responses | Corrected complete responses |
| --- | ---: | ---: | ---: | ---: |
| English | 1/9 | 9/9 | 0/6 | 6/6 |
| Nepali | 5/9 | 9/9 | 2/6 | 6/6 |

For the baseline, validate each claim and full array separately with the
original DraftClaim and Draft. The [pipeline tests](../../backend/tests/unit/test_personalized_contract.py)
exercise synthetic requests, mock HTTP, the gateway, LangChain parsing and
the release decision with digest-matched evidence. All 18 paraphrases
reached assessment. None qualified for automatic release. Diagnostics
classified 14 as semantic rejections and four as safety vetoes. All 12
responses fell back to deterministic answers. The matched controlled
formulations passed for 18/18 claims and 12/12 responses. This measures
the validator's selectivity. It cannot establish model quality or prove
every rejected paraphrase wrong.

The semantic checks still require opening-lord evidence for birth balance,
lunar strength qualifications, the distinction between sign and exact
dignity degree, and acknowledgment of unassessed factors.

## Diagnostics and decision

Local metrics separate provider schema refusal, malformed or oversized
JSON, shape and type errors, empty or prohibited prose, evidence errors,
security checks and semantic decisions. Missing qualification has a
specific label when the known attributed relation appears alone. Other
unsupported wording can receive a generic semantic rejection. Pydantic
errors project to at most six distinct codes and locations per response.
Unknown field names reduce to the parent path. No input values, exception
messages, prompts or rejected prose enter these diagnostics.

Phase 4 tool-calling development can proceed separately with deterministic
fallback. Ordinary-account generation remains disabled. Live compatibility
and free-form semantic reliability remain unqualified. No ledger was
reopened and no new inference is scheduled. The friend's approval remains
operator-reported feedback. Independent practitioner, native Nepali and
reader assessments remain pending. The existing review authorization
ends 19 December 2026 at 23:59 Nepal time.
