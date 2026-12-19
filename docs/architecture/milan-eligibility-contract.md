# Milestone 20.3E · Milan eligibility and API contract fixtures

**Updated 2026-12-19.** These synthetic fixtures define the private `POST /api/v1/milan` contract. The router is available only in the opted-in local academic demo. Profile and snapshot IDs below are fixture labels. Runtime requests use UUIDs.

The service reads both designated associations and the authorized active account in one SELECT before either decryption. It verifies both immutable payloads, calls `prepare_milan_inputs` in explicit role order and scores feasible classes using the pinned eight-component method. A fresh transaction rechecks both current revisions, ownership, snapshot bindings and account state in one SELECT before returning. Missing or invalid associations return opaque 404, stale or incompatible pairs return typed 409, same-profile and malformed requests return 422, and oversized bodies return 413. Private responses use `Cache-Control: no-store`. A missing component suppresses the total. The API and bilingual workspace are available in the [opted-in local academic demonstration](ashtakoota-maitreya-methodology.md#local-demonstration-and-public-release-gates). Comparisons are stateless.

## Eligibility fixtures

Sign and Nakshatra indices are zero-based and follow D1 order. Reconstruct feasible classifications from one closed six-decimal encoding envelope of radius `500001 / 10^12` degrees. Intersect it with half-open rational bins. Each global Pada fits wholly inside one sign and one Nakshatra, which gives the joint enumeration without taking a Cartesian product of marginal labels. [Existing precision policy](enhanced-calculation-specification.md#milan-eligibility-and-uncertainty)

| Input | Expected evidence |
| --- | --- |
| Stored `120.000000°`, nominally exact time | Cancer/Ashlesha `(3, 8)` and Leo/Magha `(4, 9)` only. The two crossed classifications are impossible. |
| Stored `0.000000°` at wrap | Pisces/Revati `(11, 26)` and Aries/Ashwini `(0, 0)` only. The canonical snapshot longitude range is `[0°, 360°)`. |
| Stored `13.333332°`, `13.333333°`, `13.333334°` | Respectively Ashwini, Ashwini or Bharani, and Bharani, in Aries in all three cases. |
| Stored `30.000000°` | Aries/Krittika and Taurus/Krittika only. |
| Stored `255.000000°` or `285.000000°` with a 15°-split rule | Both Vashya halves remain possible. A unique standard sign and Nakshatra are insufficient. |
| Stable verified unknown-time sign and Nakshatra | Require the v2 producer's joint Pada set even when both summaries are stable. Use all its half-open Pada arcs. This can establish whole-sign input while finer classes remain uncertain. |
| Verified unknown-time sign set `{3, 4}`, Nakshatra set `{8, 9}`, and star/Pada set `{(8, 4), (9, 1)}` with one-based Pada | Only `(3, 8)` and `(4, 9)` are feasible. Reject omitted or extra signs or Nakshatras, duplicates and missing Pada evidence. A contradictory summary cannot narrow the joint set. |
| Two feasible classifications and one candidate component score across all plausible pairings | Return the invariant component. With two possible values return an unavailable score for that component and suppress the total. A known zero serializes as zero. |
| Stable approximate-time observations | Emit the complete result if all eight scores are known, with a conditional total even if the other side is exact. The condition is evaluation at the supplied approximate instant. |

The `moon-civil-window-v1` producer encloses each sampled lunar cell in the same angular interval for sign and Pada binning. Every sign is nine Padas, and the producer derives Nakshatras directly from the saved Padas. An authenticated, typed v2 snapshot can still have internally inconsistent classifications because the snapshot reader validates identity and format. Milan therefore requires that both marginal sets match the projections of the complete joint Pada set. An inconsistent older payload remains readable under existing chart behavior but is unavailable for Milan. Unknown-time arcs retain all their degrees for future invariant-component checks.

## Qualified mixed evidence

For the [controlled demonstration](milan-qualification.md), either role may supply a verified v1 timed chart (0.2.0 or 0.2.1) or a v2 `moon-civil-window-v1` result. Both require Swiss provenance and the same ayanamsha. Classify the timed envelope and the full window independently. The two people need no common date or overlapping time interval. Preserve only scores invariant across every pairing. A complete comparison involving an approximate time or civil window is conditional. Any missing score takes priority over conditional status and suppresses the total. Each component carries a rule identifier for the bilingual explanation.

## API contract tests

Use synthetic owner `A`, unrelated owner `B`, current distinct profiles `P1` and `P2`, and their explicitly selected owned snapshots `S1` and `S2`. Retain an old immutable snapshot `S1-old`, a second current variant `S1-other`, a foreign pair and a deliberately corrupted envelope. Use a decrypt spy and a barrier immediately before the final access check. Drive the following through the eventual HTTP entry point. Assert no-store on success and handled failures. Exact payload keys and validation status codes belong to the eventual typed route contract.

| Stimulus | Required assertions |
| --- | --- |
| A selects `P1/S1` as bride and `P2/S2` as groom | Authorize both associations before either decrypt. Verify both immutable payloads. Recheck both associations and owner/account state together before release. Return the pinned version, eight ordered components, certainty and an optional total. Explicit role reversal reverses the kernel inputs. |
| Same profile in both roles, missing role/ID, oversized body or extraneous fields | Reject before decrypt. Bound request bytes and total work. Two distinct profiles may have identical astronomical values. |
| Swap `S1` and `S2`, substitute a foreign snapshot/profile in either role, or use unknown IDs | Return the same opaque access-denial response for missing and foreign selections. Assert zero decrypt calls even if the invalid selection is second. |
| Select `S1-old` or pass only `P1` when multiple current snapshots exist | Reject stale or incomplete selections. Selecting `S1-other` explicitly reads exactly that snapshot. There is no implicit selection, recalculation or write. |
| Corrupt an owned envelope or copy it between snapshot IDs | Fail immutable verification and release no scored response. Error detail must omit raw payload, cryptographic diagnostics and snapshot contents. |
| Different ayanamsha, unverified effective Moon source, v1 aggregate `mixed`, or v1 versus unqualified v2 | Return a stable unavailable or incompatibility reason without a total. Identical settings alone are insufficient. |
| Revise or delete `P1` or `P2`, revoke the account, or delete a selected snapshot at the barrier | Release no score from the invalidated pair. Test both roles, separate transactions and the order of the final checks. |
| Switch browser accounts while request A is pending | B cannot call the API with A's selections. The browser drops A's delayed result when session identity or selections change. This is a browser check as well as an API authorization check. |
| Inject component results with a known zero, one unavailable component, or eight conditional known scores | Preserve zero, suppress incomplete totals, serialize a complete conditional total as conditional. Integer half-point maxima are `2,4,6,8,10,12,14,16` and the total is bounded by 72. |
| Inspect success/error logs and repeated requests | No raw birth date, time, coordinates, chart envelope or other sensitive birth fields in the exchange or logs. Assert stateless repeated results, zero writes and zero AI calls. |

Keep the discrete scoring suites separate. After convention selection add all 144 sign pairs, 729 star pairs, 196 Yoni cells, every Vashya and Gana cell, 49 directed ruler pairs and combined scores, and boundary and invalid-input cases. Use independently transcribed expected vectors and practitioner-reviewed examples for the selected rules, and label shared-source regression expectations accordingly.
