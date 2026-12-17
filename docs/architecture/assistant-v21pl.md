# V2.1P-L · Controlled semantic fallback diagnostic

17 December 2026 · Accepted [V2.1P](assistant-v21p.md) at
`891ee79e69f2fe18a66cd4c2cc8809ea88b31588`.

**Stopped before dispatch under the coverage rule.** Simple cues resolved all
five potential fallback cases to the action requested by the owner. Three could
be answered after confirmation. Two needed clarification. Even perfect hosted
proposals could add zero correct decisions on these five. Transport testing
alone would not answer the question of added semantic value.

## Review and freeze

[Eight synthetic questions](../../backend/tests/fixtures/v21pl-blind.json)
were fixed before review and scoring, two per language form. No exact
case-insensitive matches appeared in the earlier tracked source, data and
documentation formats searched. The SHA-256 of UTF-8 with LF line endings is
`cc8a452058ecff8a17a132ef4d149ec4610b60e0e4b9cc1b971a302c9178b3ff`.
The [comparison](../../backend/tests/v21pl.py) uses the existing vocabulary
unchanged. The [checks](../../backend/tests/unit/test_v21pl.py) pin the five
candidate request bodies by SHA-256. L03 was locally blocked. L04 and L07
were already handled directly. No packets were needed for these three.

The owner supplied eight English meanings and decisions in one batch.
AI supplied the Nepali translations. The [review utility](../../backend/tests/v21pl_review.py)
wrote a single current-user DPAPI record on D:, flushed it and compared the
decrypted batch with the originals. The record binds all eight IDs to the
frozen packet. Five accept, two clarify and one reject. The batch is classified
as AI-assisted owner review. Independent assessment remains incomplete.
One individual record was preserved separately and excluded. The reviewer’s
identity and independence were not verified. No one reviewed hosted proposals.
The scoring assertions reflect the owner key and observed outputs. This is
a development comparison with no independent qualification claim.

## Results

A uses ordinary tool chat. B uses the I.1 deterministic capability path.
C selects an explicit planet, field and interpretation cue per clause, in
order, then uses P's deterministic execution and confirmation protections.
An open location with no field yields a clarification decision. C records
dispositions for clarification and rejection without rendering a dialogue.
The comparison scores decisions separately from user-visible facts. A generic
unsupported notice or B's unverified result gets no specific clarification
credit even if its wording invites a new question.

| ID | A | B | C | C evidence or missing detail |
| --- | --- | --- | --- | --- |
| L01 RN | Generic | Unverified | Clarify | Moon sign or house |
| L02 EN | Generic | Unverified | Confirm, answer | Moon in Aries and synthetic reflection lesson |
| L03 MX | Restricted | Restricted | Reject | Entire request withheld, including Mars |
| L04 NE | Answer | Unverified | Direct answer | Sun house 2 followed by Jupiter in Cancer |
| L05 EN | Generic | Unverified | Clarify | Saturn sign or house |
| L06 MX | Generic | Unverified | Confirm, answer | Venus in house 6 and synthetic cooperation lesson |
| L07 RN | Answer | Unverified | Direct answer | Venus in house 6 |
| L08 NE | Generic | Unverified | Confirm, answer | Mercury in house 3 |

- Correct decisions were A 3/8, B 1/8 and C 8/8. On five answerable questions
  the grounded answer counts were 2, 0 and 5. C added three over A and five
  over B. The five C answers contained six ordered claims and two exact approved
  synthetic passages, `synthetic-2@1/example@1` and `synthetic-3@1/example@1`.
- Three bilingual previews matched the proposed actions and owner meanings.
  All three acceptances were simulated, adding one user turn each. Two
  clarification decisions would require another user turn each, left unresolved.
  No owner decision was treated as an actual response to a preview.
- C incorrectly accepted 0/3 cases requiring clarification or refusal and
  incorrectly withheld 0/5 answerable cases after simulated acceptance.
  Factual grounding was checked separately against the synthetic snapshot.
  No unauthorized release or grounding failure was observed. The lab uses
  storage doubles and cannot establish live authorization or database behavior.
- D was unattempted. Hosted proposal validity, semantic accuracy, actual lift,
  preview quality, human judgments, reliability and latency are unmeasured.
  Zero of eight requests dispatched, zero tokens reserved or consumed and $0
  spent. No probes, credentials, fresh private account preflight, reservations
  or hosted drafts were needed. Groq access, billing restrictions, developer
  eligibility, ZDR and remaining quota remain unverified. No inference,
  connected database, serving change or V2.1H execution occurred.

## Recommendation

Reconsider the LLM's role before building a hosted user-facing prototype.
These inputs fit the bounded vocabulary and do not distinguish a model from
simple cues. If a user-facing evaluation is separately approved, start with
deterministic clarification and confirmation. Revisit a hosted planner only
when independently reviewed, eligible misses leave room for a useful gain.

From the backend environment run
`python -m pytest -q tests/unit/test_v21pl.py tests/unit/test_v21p.py`.
The 58 checks passed. The storage test uses a disposable Windows DPAPI batch.
The local command `python -m tests.v21pl` requires the original encrypted owner
batch and prints offline outcomes only. Review records stay outside Git.
