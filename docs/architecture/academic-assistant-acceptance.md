# Local Assistant acceptance and publication

For the published 17-pair corpus see [the local acceptance record](#prepared-corpus) and [launch commands](#run-the-published-batch-on-the-provisioned-machine). The first check below is for the separate synthetic demo.

## Connected check

Use two Windows PowerShell terminals in the repository under the provisioning
account, with access to Win32_Process via CIM and the same loopback network.
In the first run `./scripts/academic-demo.ps1 -Action Start` and wait for
“demo ready”. In the second run the following against the existing synthetic
0020 installation only. The password goes directly to the browser on stdin.

```powershell
. ./scripts/env.ps1
$secret = ConvertTo-SecureString -String (Get-Content -Raw D:/DevCache/Kundali/academic-demo-0020/secrets.dpapi).Trim()
([Net.NetworkCredential]::new('', $secret).Password | ConvertFrom-Json).accounts.user | node frontend/e2e/academic-assistant.mjs
./scripts/academic-demo.ps1 -Action Stop
```

Wait for both consoles to report shutdown before starting again. Allow a full
minute between six-turn runs for the chat rate limit. If CIM fails, use a
Windows session with query access. Never remove a PID file or kill by PID.
After an interruption the supervisor waits for PostgreSQL to replace an
unchanged stale record only after confirming its PID is absent.

On 12 December 2026 Start → Stop → Start succeeded with the existing cluster
and verified TLS. Both interfaces cited the same synthetic English Tier 1
Venus revision. The excerpt exists inside a closed disclosure. Open its
summary in the matching turn before waiting for visibility. The check compares
the exact returned passage, language label, lang attribute and citation ID,
closes the disclosure, checks question order and clears the unsaved thread.
Rahu lacked sufficient evidence and the two-node question was unsupported in
both languages. This verifies bilingual interaction with an English source.
A reviewed Nepali source still needs separate acceptance.

## One accepted pair at a time

Keep genuine records outside the synthetic installation. Use the authorized
local editorial environment for the following steps.

1. Match both rows in the private [review packet](assistant-knowledge-review.md)
   (`D:\DevCache\Kundali\rag-qualification-5ed5701\practitioner-confirmation.csv`)
   to the exact language, text SHA-256, source, revision, rule and scope.
   Record the real review reference, date, decision, rationale, explanation
   purpose, translation equivalence, rights evidence and local display authority.
   Re-review corrections under a new digest. All 34 rows lacked recorded
   decisions and authority on inspection. Four prior English display records
   confer no new purpose or translation approval. Keep external processing off.
2. **Original practitioner text** — The approved author uses Astrologer →
   Knowledge authoring → New entry, sets language and applicability, writes
   the explanation and limitations, saves and checks attribution, completes
   only truthful declarations and selects Submit for editorial review.
   An independent editor uses Admin → Knowledge library → Contribution queue → Accept as a
   candidate → Record decision after checking the submitted revision.
   Stop at Accepted candidates for genuine Tier 1 work. Local academic
   publication requires fictional approvals. Real promotion still needs
   contributor publication permission, independent authorization and qualified
   lifecycle safeguards. Never relabel contributions as library sources.
3. **Eligible Tier 2 or 3 sources** — For an existing published display
   approval go directly to step 5 after verifying the active revision.
   For new source-derived passages prepare separate language manifests from
   the [drafts](assistant-draft-manifests/). The originals have unresolved
   rights and empty permitted uses. Use only documented rights that cover
   reproduction, redistribution and adaptation for the intended audience,
   including the translation. Update provenance and checksums, use a forward
   version for changed existing records and retain the original files.
4. In Admin → Knowledge library → Source library choose Import draft manifest → Validate
   manifest. Check the digest and release contents, then Confirm draft import.
   In Provenance & rights select Record human rights clearance. In Passages
   select Approve passage editorially and Approve exact text for display for
   each accepted revision. Supply the actual review references. Inspect
   predecessor supersession and every affected approval before Publish release.
5. Reopen Passages, check exact text, citation version, language and typed
   applicability. Use Record explanation attestation with the genuine review
   reference only if the text explains that scope. Verify reviewed status.
   Leave index entries and unsupported interpretations ineligible.
6. Immediately ask User → Assistant one in-scope question and a paraphrase
   per language. Expand sources and compare the revision, exact passage,
   language and scope with the accepted records. An English fallback cannot
   qualify a Nepali source. Test an uncovered neighboring concept for safe
   abstention. Record results privately. Remove the attestation for incorrect
   scope or withdraw the release for rights problems and retest.

## Mercury and Jupiter

On 12 December 2026 the separate local Nepal editorial database published
four unchanged Tier 2 passages from [pairs 03 and 04](assistant-knowledge-review.md#03--mercury).
The earlier synthetic results and blank worksheet counts above predate this release.

**Review record.** “Operator-reported practitioner acceptance of the four unchanged Mercury and Jupiter bilingual revisions.”
The operator confirmed bilingual equivalence, authorized the exact explanations
and display, and permitted local Nepal academic reproduction, redistribution
and adaptation to the extent of the owner's rights. The practitioner’s
identity, credentials, review date and signature were not supplied. The date
in the local worksheet records the operator's confirmation. No independent
certificate, hosted use, external processing or unrestricted distribution was authorized.

**Basis for this limited release.** [Wellcome](https://wellcomecollection.org/works/afmgm695)
marks the 1885 Iyer English edition as public domain. A
[Public Domain Mark](https://creativecommons.org/publicdomain/mark/1.0/)
describes status. The [January 1906 account](https://iapsop.com/archive/materials/theosophist/theosophist_v27_n4_jan_1906.pdf#page=68)
already describes N. Chidambaram Iyer as deceased. Even using 1906 as an
upper bound, the ordinary life plus 50 years in section 14 of
[Nepal’s Copyright Act](https://www.wipo.int/wipolex/en/legislation/details/7230)
has elapsed. Sections 3, 7 and 24 distinguish the new expression and
authorization to use it. The local manifests record the project adaptations
as licensed under the owner's express permission. The release does not rely
on a general academic exemption or include scans. The [page 14 image](https://iiif.wellcomecollection.org/image/b2488442x_0054.jp2/full/1050,/0/default.jpg)
and IIIF manifest matched their recorded hashes. Chapter II verse 1 supports
Mercury's speech and first-prince images and Jupiter's knowledge and counsel
images. The selected scope makes no personal predictions.

The Admin API validated and imported only these two chunks per language,
recorded rights clearance, editorial acceptance and exact display approval
with typed explanation purpose, then published each release. Both use
`planet_general`. Citation suffixes are `/mercury-symbolism@1` and
`/jupiter-symbolism@1`. The original draft files remain unchanged.

| Release | Canonical manifest SHA-256 |
| --- | --- |
| kundali-jataka-symbolism-en@1 | `331ec2c6729d1709282c520018afdf07ae9d35eb12518d21758afb7fbcde85fb` |
| kundali-jataka-symbolism-ne@1 | `3ed57f4e6b21f2f300e2012a5b1831a138fbb18206a6427a514d1c890e1dc12f` |

**Connected acceptance.** The [browser check](../../frontend/e2e/editorial-assistant.mjs)
pins all four UTF-8 passage digests. English, Devanagari Nepali, Romanized
Nepali and mixed questions each returned 4/4 exact targets and citations
across two planets and two response languages. All eight Nepali replies
used Nepali evidence. Both missing-evidence cases, an ambiguous request and
an unrelated chemistry question abstained. These are scoped regression cases.
On a separate PostgreSQL copy, the application API revoked Nepali Mercury
display and returned English fallback. Withdrawing English then suppressed
Mercury completely while Jupiter retained Nepali evidence. Withdrawing
Nepali suppressed Jupiter too. The connected matrix passed on the original
database after the rehearsal.

### Run the published batch on the provisioned machine

Use the provisioning Windows account with CIM access. The private local
directory contains eight release manifests, the complete-confirmation.csv worksheet,
protected credentials and a local configuration of the existing supervisor.
Keep these files on D:. From the repository in PowerShell run

```powershell
D:/DevCache/Kundali/editorial-nepal/local.ps1 -Action Start
```

Wait for readiness. In another terminal use the following command, sign in
at [the local application](http://127.0.0.1:3198/login) as
`editorial-reader@example.com`, then clear the clipboard. Open Assistant and
select the desired interface language. The local administrator uses
`-Role admin` and `editorial-admin@example.com`.

```powershell
D:/DevCache/Kundali/editorial-nepal/local.ps1 -Action Password -Role user
```

For automated verification allow a minute since the last reader request.
The connected test uses the authorized Synthetic Ashwini 01 profile and takes several minutes. It waits 61 seconds after each ten turns. Run it without concurrent reader requests.

```powershell
. ./scripts/env.ps1
$secret = ConvertTo-SecureString -String (Get-Content -Raw D:/DevCache/Kundali/editorial-nepal/secrets.dpapi).Trim()
([Net.NetworkCredential]::new('', $secret).Password | ConvertFrom-Json).accounts.user | node frontend/e2e/editorial-assistant.mjs
D:/DevCache/Kundali/editorial-nepal/local.ps1 -Action Stop
```

## Prepared corpus

On 12 December 2026 the operator accepted the remaining 15 bilingual pairs
and reported that a practising astrologer had reviewed them and recommended
proceeding. The operator explicitly resolved the sign list in favor of
Libra and Aquarius. The private worksheet records the operator report date.
No practitioner identity, credential, signature or independent decision
was inferred. An AI-assisted comparison of each pair found no material
difference in meaning or caveats. This was not independent human translation
certification. All 34 texts matched the worksheet and frozen review packet
at 752c81e byte for byte after UTF-8 encoding, including draft wording.

**Inventory.** All rows have one English and one Nepali revision published
with active exact-text display and reviewed explanation purpose. Each row
covers four input styles per response language. Counts refer to cited parts
in compound requests. [Citation pins](../../frontend/e2e/editorial-citations.json)
bind both languages to the exact rule, source and revision, digest and locator.

| Pair | Subject | Approved explanatory scope | Tier | EN | NE |
| --- | --- | --- | --- | --- | --- |
| 01 | Rahu | Ascending node and entry names | 2 | 4/4 | 4/4 |
| 02 | Ketu | Descending node and entry name | 2 | 4/4 | 4/4 |
| 03 | Mercury | Speech and first prince | 2 | 4/4 | 4/4 |
| 04 | Jupiter | Knowledge and counsel | 2 | 4/4 | 4/4 |
| 05 | Venus | Desire and counsel in distinct analogies | 2 | 4/4 | 4/4 |
| 06 | First house | Whole Sign starting point | 3 | 4/4 | 4/4 |
| 07 | Fourth house | Home, relatives, education and comfort | 2 | 4/4 | 4/4 |
| 08 | Seventh house | Opposite position and encounter analogy | 3 | 4/4 | 4/4 |
| 09 | Tenth house | Occupation and knowledge, no career forecast | 2 | 4/4 | 4/4 |
| 10 | Twelfth house | End of the count and cycle analogy | 3 | 4/4 | 4/4 |
| 11 | Aries | Ram and initiative teaching image | 3 | 4/4 | 4/4 |
| 12 | Taurus | Bull and steadiness teaching image | 3 | 4/4 | 4/4 |
| 13 | Libra | Scales and balance teaching image | 3 | 4/4 | 4/4 |
| 14 | Aquarius | Water bearer and sharing teaching image | 3 | 4/4 | 4/4 |
| 15 | Moon in Ashwini | Historical motif with lunar-strength qualification | 2 | 4/4 | 4/4 |
| 16 | Moon in Ashwini Pada 1 | First quarter of the sidereal arc | 3 | 4/4 | 4/4 |
| 17 | Active Ketu Mahadasha | Nominal seven years, opening balance and year convention | 3 | 4/4 | 4/4 |

**Rights and source checks.** All releases are local Nepal academic only.
The operator permits reproduction, redistribution, adaptation, exact display
and explanation within project-controlled rights. External processing and
unrestricted distribution remain unauthorized. The historical editions and
the project's licensed adaptations are distinct. The Admin workflow created
six separate version-one releases with no predecessor. Both original releases
retained their four exact approval IDs. Private authorizations, manifests,
source renders and inventory readbacks remain on D:.

- The [Jātaka edition](https://wellcomecollection.org/works/afmgm695) and
  term evidence above apply to the fourth and tenth house note on page 12,
  Venus on page 14 and the nodes on page 15. The tenth-house adaptation
  uses occupation for the printed term avocation. Neither version predicts
  employment.
- [Wellcome's separate Saṃhitā record](https://wellcomecollection.org/works/hzaaf9ak)
  identifies the 1884–85 edition, Part II printed at Foster Press, Madras,
  in 1885, translated by N. Chidambaram Iyer and marked public domain.
  The translator was [deceased by January 1906](https://iapsop.com/archive/materials/theosophist/theosophist_v27_n4_jan_1906.pdf#page=68),
  placing this edition beyond the ordinary term in
  [Nepal Copyright Act section 14](https://www.wipo.int/wipolex/en/legislation/details/7230).
  The IIIF artifact and page 235 digest matched the pins. Chapter LIV (101),
  verse 1 gives the motif and the note on page 238 qualifies its full effect
  by lunar strength. Both versions retain that condition. The app verifies
  placement only. It cannot infer strength or a person's character from it.
- Nine pairs trace to the project's AI-assisted educational drafts in the
  [frozen packet](https://github.com/gyr0byte/Kundali-SYP/blob/752c81e6968a80d729d55dd10684425837c35a6c/docs/architecture/assistant-knowledge-review.md).
  The earlier Contributions suggestion did not establish outside authorship.
  Houses 1, 7 and 12 use Whole Sign counting. The encounter, cycle and sign
  images are original teaching devices. Pada and Dasha explain the implemented
  geometry and timeline. No practitioner-authored contribution was identified.
  Tier 1 permissions, independent authorization and lifecycle restrictions
  are unchanged.

**Verification.** Each response language received 24 multi-part positive
turns, covering all 17 pairs in English, Devanagari Nepali, Romanized Nepali
and mixed input. The browser compared the claim and citation rules, revision,
visible source language and exact disclosed text. The reader's synthetic
Moon was at 1.1142° sidereal, Ashwini Pada 1. The owned snapshot's period
API confirmed active Ketu MD until 18 June 2030 UTC. Recheck the test context
after that boundary. General requests omitted the snapshot. Requests for
Rohini or Venus MD on this chart, ambiguous targets, atomic mass, unsupported
personal predictions, lunar strength, missing chart context and missing Saturn
evidence produced no cited answers. These are scoped regressions only.

After a label correction and restart, single-question browser checks in both
languages verified the educational label on Aries and the traditional label
on house 4, Mercury and Jupiter. With the synthetic chart selected, the
Assistant still declined lunar-strength and wealth-prediction requests.

On a private PostgreSQL copy the authenticated Admin API published identical
Nepali Jātaka packet texts at version two. All five prior approvals became
superseded and Venus cited the replacement. Revoking its display produced
English fallback. Withdrawing English then removed Venus from both languages.
Rahu retained Nepali evidence and Mercury and Jupiter remained available.
The active editorial database was unchanged by the rehearsal.

**Historical gap.** At the end of that run four planets, eight signs and
seven houses lacked general passages. The following release closes those
gaps. Other placements, quarters and periods still need their own evidence.

## Foundation publication

On 12 December 2026 the operator accepted both languages in
[F01–F19](foundation-review.md) at `0bbb16682b03f020e72519b46c382a3b3deedd0b`,
confirmed equivalence and reported that a practising astrologer found the
pairs satisfactory. This is operator-reported review. The operator authorized
local Nepal academic reproduction, redistribution, adaptation, publication,
exact display and explanation within controlled rights. External processing
and unrestricted public distribution remain unauthorized.

Before import, all 38 NFC UTF-8 passage digests matched the packet, worksheet
and four draft manifests. The edition artifacts and five page images matched
their pins. The private Tier 2 releases updated provenance and rights metadata
while retaining every chunk, locator and applicability rule. Authenticated
Admin validation preceded import, rights clearance, editorial acceptance,
exact display approval with explanation purpose and publication. No prior
release was superseded. The following hashes identify the canonical **release**
manifests. Keep operator records and approval IDs on D: outside Git.

| Source at version 1 | Revisions | SHA-256 |
| --- | ---: | --- |
| kundali-foundation-jataka-en | 11 | `575ad1c647316365c40224ead0388d0c35719c9c411e69de1bd7755b3ec7ef39` |
| kundali-foundation-jataka-ne | 11 | `b78b4d30c6af741ad4289ae7c887e0e80bc813dd85d06d18521b5b9dd71e1bfc` |
| kundali-foundation-samhita-en | 8 | `8c5008f0bf6dca0ffc1360f85a95b9713fe88c257c6859748286f74a734369f5` |
| kundali-foundation-samhita-ne | 8 | `0c6e512c3031afb51a03804bc10b99b1bce64c9990825faf7e383df39c07aa2f` |

Readback found 72 distinct active approval IDs across 12 releases. The
original 34 IDs, citations, digests and cleared sources remained intact.
All 72 texts, languages, rules, chapter/page/verse locators, publication
states and purpose reviews matched the inventory.

Use the existing local reader command above with
`--foundation-published` for the 19 additions, no argument for the original
17 pairs and `--conversation` for natural wording. Allow a full minute
between suites using the same reader. Reserve `--foundation-gaps` for the
historical prepublication inventory only. Never reimport the review drafts
into the active library to run a test.

The new matrix verified 152/152 supported parts across four question styles
and two response languages, with 76 native Nepali citations. The first
attempt timed out on the last subject in a group because the UI renders
a single answer directly in the reply. The corrected check opens that
reply’s disclosure, retaining the same checks on target, citation ID,
version, source language, locator, passage hash and visible exact text.
Ambiguity, prediction and physical mass requests produced no evidence.

The original chart and general matrix passed 136/136 with 68 native Nepali
disclosures. The mixed control now requires a supported Saturn citation
alongside two unsupported clauses. Both locales retained the missing-snapshot
and wrong-chart checks. Together the matrices covered 288 cited parts,
144 per response language. Counts exclude extra control turns. These runs
used the published inventory with the original parser before restarting
for the targeted conversational changes. These are scoped regressions,
with [independent quality assessment still open](integrated-acceptance-traceability.md#language-quality-and-evidence).

After restart on `c2d5472`, all 72 approval IDs matched the post-publication
inventory. Four conversational paraphrases per locale passed the same
disclosure checks. Two exclusions per locale returned no evidence. Starting
a second browser immediately after those ten turns reproduced HTTP 429 on
the first question with a 54-second Retry-After. The runner validates that
header, waits 61 seconds and retries that first submission once. The second
suite then passed. The server still enforces ten chat turns per account
per minute in the running process. This reproduces a first-turn failure
mechanism. The earlier assertion did not capture its HTTP status, so its
original cause remains uncertain.

## Phase 2 publication and connected acceptance · 12 December 2026

The operator accepted all 127 pairs in the [frozen review packet](phase2/README.md) at
`48ccbd6a69e91deeb0df6a8eaaccc4e3d5a7aa13`, without exceptions. The operator
reported satisfactory practitioner review and confirmed English–Nepali equivalence.
No independent translation certificate, practitioner identity or signature was supplied.
The grant covers adaptation, translation, reproduction, redistribution, publication,
exact display and explanation within the operator's authority for controlled Nepal
academic use. External processing and unrestricted public distribution remain excluded.

The archived public-domain editions, the [January 1906 account, printed p. 308](https://iapsop.com/archive/materials/theosophist/theosophist_v27_n4_jan_1906.pdf#page=68)
and [Nepal's term of protection, section 14](https://www.wipo.int/wipolex/en/legislation/details/7230)
support the historical source assessment. The Tier 3 lessons describe project mechanics.
No additional modern translations were cleared. All eight frozen manifest hashes,
23 scan images and the pinned project artifact matched. Private release manifests
preserved every chunk, rule and locator. The repository worksheet and manifests
remain the original blank review materials. Keep completed decisions, release files,
approval IDs and inventories private.

Authenticated Admin validation preceded import, separate rights clearance, editorial
approval, exact display approval with typed explanation purpose and publication.
All eight sources are new version 1 releases. The original 12 releases and 72 active
approval IDs, digests, rights, locators and explanation decisions matched the saved
pre-change inventory.

| New batch | Pairs | English release SHA-256 | Nepali release SHA-256 |
| --- | ---: | --- | --- |
| Jātaka placements | 62 | `5d96a8e75d7be47c019267e8174d0b34507db475fcdf2b027602ab47a2d79537` | `45ecc5ec4a0fc60ec94569dd625789b52d015031c59c285149d1c13cae515fe0` |
| Jātaka dignity | 33 | `e9047b67b2f0eba90167564a5a597e7dc51b9470b0549ba9e7474eb642f03812` | `e12da376bf975c3ffce0eca0d20a8230d7f54d9aef2d4d1e1f1bc80d8141a757` |
| Saṃhitā | 24 | `14fc312491007ef75d75d0951cb2bf1b6f7396238ced534a1d2e5fea2da12055` | `8123d2ca4bfc745a98d8ae70198ebbfa11369869cfeae14616a6edb03468ab43` |
| Vimshottari | 8 | `41c0b1960dd5946468cb343002091d7056af1c781e05ae7988665e492afd3ab3` | `322ffdbf4ed5e414930a82ebfbaa52b8d17aa6381c6d665cfb75725f54e7755f` |

**Connected result.** The local reader API returned all 254 new revisions in the
requested language across 43 synthetic charts, including one with approximate time.
Each answer matched the selected snapshot, fact or active period, typed target,
citation, version, locator, passage and digest. Opening Ketu supported the original
lesson in both languages. Later active Ketu withheld it in both. A conflicting
placement and a prediction request disclosed no passage. On a temporary isolated
database copy, cross-account access returned 404. Removing explanation purpose,
revoking display and withdrawing rights blocked the affected evidence while an
unaffected sign explanation remained available. The copy was disposed of.

After application and database restart, all 326 active approvals and 20 source
records matched the immediate post-publication readback. Bilingual samples covered
the five new scopes plus Saturn, Ashwini and Ketu. The 163 pairs comprise nine
general planets, twelve general signs, twelve general houses, one Pada, 25 birth
Moon motifs, nine Mahadashas, 30 house placements, 32 sign placements and 33
dignity explanations.

**Replay.** Run `tests/unit/test_phase2_packet.py` from the backend with pytest.
The [synthetic inputs](../../backend/tests/fixtures/phase2-synthetic-charts.json)
use Kathmandu civil time, Lahiri, whole signs and the default 365.25-day year.
The offline test fixes the lookup at 16:45 UTC on 12 December 2026 because current
Mahadashas change. It verifies routing and applicability without importing content.
These developer tests and connected API results do not establish browser rendering,
independent semantic quality, full classical strength conditions or generative
readiness. The [closed comparison procedures](generative-foundation.md) still apply.
