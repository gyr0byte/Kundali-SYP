# Kundali 15.4C candidate corpus review

The [shortlist review](knowledge-shortlist-review-15.4c.md) records the subsequent visual verification, current image-pin findings and proposed nine-passage manifests. The findings below document the initial 35-passage assessment.

**Decision pending human review for all 35 candidates.** The nine items marked **Initial** are proposed for the first publication review. **Later** items are technically plausible and outside the first release scope. **Hold** items have a safety veto or an unresolved suitability condition. Record actual operator findings and decision references in the authorized editorial workflow after review.

## Baseline and audit

- Reviewed `main` at `7845dad59e034911b183bd83e12fed15e0d47dc1`, matching the local `origin/main` tracking ref. Commit subject is `feat(knowledge): add secure bilingual editorial administration`. The upstream is `origin/main` and origin is `https://github.com/gyr0byte/Kundali-SYP.git`. The remote tip was not queried.
- The pre-existing untracked `gap-analysis.md` had SHA-256 `40f6efe0db37c8f782ad501d2a0e9e9a0215c3b3c34c09f03ab6c19ea6e17781`. The project environment script was loaded using a process-scoped PowerShell policy override because the initial dot-source was blocked.
- Offline `parse_manifest` accepted both schema v1 manifests, verified 35 UTF-8 passage SHA-256 values and both canonical source-content SHA-256 values. The source-content digest hashes sorted `[key, text]` pairs. The editorial API fingerprint hashes the canonical validated manifest with sorted permitted uses. Both input manifests were preserved.
- Checked 35 unique application-generated citation IDs and eight distinct image URLs/pins for consistent edition, archive ID and printed page mapping. Wellcome IIIF Presentation 2 JSON and all eight exact JPEG URLs were inaccessible in this session, so their pinned byte hashes remain unverified. Archive OCR corroborates the cited material as noted below and can contain recognition errors.
- The exact-text safety check passed 26 items and vetoed nine. All nine proposed prompts resolved to their expected typed targets in local checks. The two chart-specific items required a matching trusted placement, remained conditional with approximate evidence and did not resolve with uncertain evidence. A midpoint check matched all 108 sign subdivisions to the calculation engine's Nakshatra/Pada geometry.
- All candidate text below is reproduced from the project manifests as **Kundali-authored English paraphrase**. Source terminology, proper names and numeric values may be retained. Contextual limits added by Kundali are editorial wording. Confirm any close phrasing against the scan and ensure the serving UI and operator record communicate the paraphrase attribution.

| Release | File SHA-256 | Source-content SHA-256 | Canonical API manifest SHA-256 |
| --- | --- | --- | --- |
| Jātaka | `c6d4bf58554f1b47b5c2055789a3f71c8db498eb1aa7aeda94e077c6fe7ca9df` | `a6ed86b94240ad7e008fab1a615fc183393edbdadc3804eab3d0f75d2d8ce126` | `af3833d5f613b6b2d77976df2a77d9134477b9c5c5459356d5e51220326b0953` |
| Saṃhitā | `bf276ef600518c1816045df097e1b595199f9024798f7a6acb82b5a02bb14d19` | `e066b43fc1fcdc1936f26b5e6163f42141574094406cd7fa5aabe1cdbd61c3ce` | `334ed9e600b7873ae220f4e2780b9967c676d82157e3a1461d383c9f3f915bf4` |

## Edition and rights review

**Jātaka.** Varāhamihira, *The Brihat Jataka of Varaha Mihira*, translated into English by N. Chidambaram Iyer, Madras, Foster Press, 1885, Aryan Miscellany. Wellcome identifies the item as Public Domain Mark and provides the source credit. The separate 1885 archive copy's OCR corroborates Ch. I's table and house notes and Ch. II's analogies and nodes. Ch. I verse 13 starts before p. 10 in that OCR. The pinned locator points to Iyer's reference table on p. 10, so verify that table specifically. Use the Wellcome pages for final equivalence. [Wellcome catalogue](https://wellcomecollection.org/works/afmgm695) · [Wellcome IIIF manifest](https://iiif.wellcomecollection.org/presentation/v2/b2488442x) · [1885 Iyer OCR](https://archive.org/stream/brihatjatakavar00iyergoog/brihatjatakavar00iyergoog_djvu.txt)

**Saṃhitā.** Varāhamihira, *The Bṛihat saṃhitâ of Varaha Mihira*, translated into English by N. Chidambaram Iyer, South Indian Press, Madura, Part I (1884) and Foster Press, Madras, Part II (1885), Aryan Miscellany, Samhita series, two volumes in one. Every candidate is from Part II. Wellcome identifies the item as Public Domain Mark and provides the source credit. The archive OCR for accession `b29353130` corroborates LIV (101) entries, including the Moon-strength note, and LV (102) sign divisions. Use the numbered body entries, especially where the running header advances to the next chapter. The separately bound *Hindu Zodiac* is outside the candidate source. [Wellcome catalogue](https://wellcomecollection.org/works/hzaaf9ak) · [Wellcome IIIF manifest](https://iiif.wellcomecollection.org/presentation/v2/b29353130) · [OCR for the Wellcome accession](https://archive.org/stream/b29353130/b29353130_djvu.txt)

**Rights pending for both editions and every item.** Each manifest names Wellcome as custodian, links the catalogue record and Public Domain Mark, gives attribution and asserts reproduction, redistribution and adaptation. Its jurisdiction line and Commit 12.1 research note leave human clearance open. The mark records an assessment. Creative Commons expressly flags territorial differences and potentially surviving moral rights. Confirm actual launch, hosting and accessible distribution territories, including Nepal if served there, and assess the 1884–1885 English translation and Iyer's notes or tables in addition to the underlying Sanskrit work. Identify the applicable term rules and document translator identity and death-date evidence wherever required. Document scope for storing, adapting and displaying the reviewed prose, catalogue credits and outbound links, plus scan reuse and digital-surrogate terms if images would be copied or served. Confirm authorship and project authority for the English paraphrases and any future translations. Neither manifest lists third-party processing. [Creative Commons Public Domain Mark 1.0](https://creativecommons.org/publicdomain/mark/1.0/) · [Wellcome collection access policy](https://wellcomecollection.org/access-policy)

**Evidence to collect before clearance.** Save the two official catalogue rights/credit records, the two raw IIIF manifests and the eight exact JPEGs linked below on D:. Compare the original response bytes against the manifest pins and map image identifiers to printed leaves using the IIIF metadata. Capture title pages/imprints, relevant heading, verse/table/note boundaries and a human comparison of each proposed paraphrase to its full source context. Use the Saṃhitā Ch. LIV note on p. 238 along with the four natal entries. If bytes differ, inspect whether the publisher regenerated the image or content differs and preserve the evidence before proposing any digest or version change.

## First release proposal and coverage

- **Two node definitions** for general Rahu and Ketu questions. Iyer's terminology maps directly to supported node identities.
- **Three house definitions** for general questions about houses 4, 5 and 10. These give bounded terminology without inferring personal attainment or circumstances.
- **Two sign divisions** for general Aries and Taurus questions. Adjacent signs show how Krittika is divided across a boundary and can be checked together in LV verse 1.
- **Two exact planet/sign pairs**, Sun/Aries and Moon/Taurus. They explain Iyer's distinction between a sign and a traditional principal degree for supported chart interpretation prompts. The condition is a trusted planet/sign placement. It does not evaluate exact-degree dignity, strength or outcomes.

Expected coverage is nine English passages after successful publication and live verification. The current local selector prefers the requested language but can present the original English passage with a Nepali answer wrapper and passage-language indicator. There is no Nepali corpus text in either manifest. General planets other than the nodes, the other ten signs and the other nine houses remain outside this first set. The batch adds no planet-in-house interpretations, no extra planet/sign combinations, no Moon–Nakshatra motifs, no individual Pada meanings and no Vimshottari meanings. Supported deterministic facts remain available independent of corpus coverage. Unsupported interpretations should abstain.

## Proposed supervised release procedure

1. Complete the human source, editorial and territory reviews above and record accountable decisions with real references. Confirm how the user-facing citation presents Kundali's paraphrase attribution and source credit with the existing UI. Resolve factual, rights and wording issues before freezing the reviewed text.
2. Decide the v1 draft shape before any import. The recommended operating choice is to import the original reviewed v1 manifests as disabled drafts only if the operator explicitly authorizes storing all 35 candidates. Approve and display-enable only the nine selected chunks. Unselected chunks stay pending or are rejected through an explicit accountable human decision. If only selected passages may be stored, prepare separate reduced v1 manifests before the first import, recompute the source-content and canonical manifest digests, and revalidate exact text, citation IDs and lineage. Never replace an already imported v1 with different content or metadata under the same release identity.
3. With separate operator authorization, use the active administrator's **Knowledge library** in the authorized development environment backed by the editorial role. Use `POST /api/v1/admin/knowledge/manifests/validate` to review lineage, digests and safety results. Import using `/manifests/import` with `expected_manifest_sha256`. Verify disabled source releases, pending rights and pending chunks before any clearance.
4. Under `/api/v1/admin/knowledge/sources/{source_id}/{version}`, record source rights via `/rights/clear` using the real `review_reference` and `expected_manifest_sha256`. Record approved passage decisions via `/chunks/{chunk_key}/editorial/approve` using `citation_id`, `expected_content_sha256` and the actual editorial `review_reference`. Follow with `/chunks/{chunk_key}/display/approve` bound to the citation, the same hash, `expected_language`, `expected_source_version` and the actual display `review_reference`.
5. Review each release's readiness and approval inventory. For the full shortlist, expect seven usable Jātaka passages and two usable Saṃhitā passages, with zero usable unselected passages. Publish each release separately via `/publish` using `publication_review` and `expected_manifest_sha256`. The guarded API requires at least one eligible active exact-text approval per release.
6. After authorized publication, verify the nine representative prompts from the candidate entries with synthetic chart contexts where required. Verify matching citations, attribution, language display, approximate conditions, uncertain/mismatched abstention, absence of vetoed/deferred text and expected fact-only behavior. Confirm lifecycle audit events and exact active display inventory. If a passage must stop serving, use display revoke or release withdrawal according to scope. Use the rights-withdrawal action for actual rights loss so linked review evidence is purged. Corrections to imported immutable content require a forward release and a new logical revision where content, locator or applicability changed.

## Candidate review entries

Each entry inherits its edition's rights evidence and unresolved territorial review above. Source links identify the exact bytes expected by the manifest pins.

### Brihat Jātaka · Iyer, Foster Press, Madras, 1885

Wellcome accession `b2488442x`. Raw IIIF manifest expected SHA-256 `cbfbdf9d96e378f8b925ac0b94585dbb62e435bb3c357c9094677df7398b4dbf`. [Catalogue](https://wellcomecollection.org/works/afmgm695) · [Pinned IIIF manifest](https://iiif.wellcomecollection.org/presentation/v2/b2488442x)

#### sun-symbolism

- **Pending human review · Hold.** Exact-text local safety vetoed.
- **Citation ID** `brihat-jataka-iyer-1885@1/sun-symbolism@1`
- **Locator** Ch. II, printed p. 14, verse 1. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b2488442x_0054.jp2/full/1050,/0/default.jpg)
- **Applicability** `planet_general` · planet Sun.
- **Context and review concerns** Soul and king belong to separate historical analogies. Keep the referent general and avoid spiritual rank or predictions. The word ‘court’ triggers the legal vocabulary veto.
- **Passage SHA-256** `3ded907cec4725e9eaef8068d5a4d16ed410f8972c19e6bdf7882d09855fa471`

> In the text's Kalapurusha analogy, Sun represents the soul. In its separate court analogy, the same planet takes the role of a king. These are symbolic descriptions.

#### moon-symbolism

- **Pending human review · Hold.** Exact-text local safety vetoed.
- **Citation ID** `brihat-jataka-iyer-1885@1/moon-symbolism@1`
- **Locator** Ch. II, printed p. 14, verse 1. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b2488442x_0054.jp2/full/1050,/0/default.jpg)
- **Applicability** `planet_general` · planet Moon.
- **Context and review concerns** Mind and king are symbolic roles. Avoid inferring mental state, temperament or status. The word ‘court’ triggers the legal vocabulary veto.
- **Passage SHA-256** `be3aea35d7751c9ec5dafd93d7506637b405bc1f5086b6f926af95b735f352fc`

> In the text's Kalapurusha analogy, Moon represents the mind. In its separate court analogy, the same planet takes the role of a king. These are symbolic descriptions.

#### mars-symbolism

- **Pending human review · Hold.** Exact-text local safety vetoed.
- **Citation ID** `brihat-jataka-iyer-1885@1/mars-symbolism@1`
- **Locator** Ch. II, printed p. 14, verse 1. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b2488442x_0054.jp2/full/1050,/0/default.jpg)
- **Applicability** `planet_general` · planet Mars.
- **Context and review concerns** Strength and general are symbolic roles. Avoid inferring physical strength, aggression or military aptitude. The word ‘court’ triggers the legal vocabulary veto.
- **Passage SHA-256** `a6028071587456728376332645721e4f5979718cdec41a1f8fbe8b7132551ca3`

> In the text's Kalapurusha analogy, Mars represents strength. In its separate court analogy, the same planet takes the role of the general. These are symbolic descriptions.

#### mercury-symbolism

- **Pending human review · Hold.** Exact-text local safety vetoed.
- **Citation ID** `brihat-jataka-iyer-1885@1/mercury-symbolism@1`
- **Locator** Ch. II, printed p. 14, verse 1. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b2488442x_0054.jp2/full/1050,/0/default.jpg)
- **Applicability** `planet_general` · planet Mercury.
- **Context and review concerns** Speech and first-prince imagery are source terminology. Avoid inferring fluency, ability or rank. Verify the ordinal against the leaf. The word ‘court’ triggers the legal vocabulary veto.
- **Passage SHA-256** `3364fe92a67d3026c44934de573f9e6761297465b6414841ea6a3b631de890a2`

> In the text's Kalapurusha analogy, Mercury represents speech. In its separate court analogy, the same planet takes the role of the first prince. These are symbolic descriptions.

#### jupiter-symbolism

- **Pending human review · Hold.** Exact-text local safety vetoed.
- **Citation ID** `brihat-jataka-iyer-1885@1/jupiter-symbolism@1`
- **Locator** Ch. II, printed p. 14, verse 1. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b2488442x_0054.jp2/full/1050,/0/default.jpg)
- **Applicability** `planet_general` · planet Jupiter.
- **Context and review concerns** Knowledge, health and counsellor are historical categories. Keep health strictly symbolic and exclude wellness or diagnostic claims. Verify the role spelling against the leaf. The word ‘court’ triggers the legal vocabulary veto.
- **Passage SHA-256** `cb9d47039a1ee15bac7e4fae7a1226da29b2828addc9f7c4798dce8be57b2790`

> In the text's Kalapurusha analogy, Jupiter represents knowledge and health as symbols. In its separate court analogy, the same planet takes the role of a counsellor. These are symbolic descriptions.

#### venus-symbolism

- **Pending human review · Hold.** Exact-text local safety vetoed.
- **Citation ID** `brihat-jataka-iyer-1885@1/venus-symbolism@1`
- **Locator** Ch. II, printed p. 14, verse 1. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b2488442x_0054.jp2/full/1050,/0/default.jpg)
- **Applicability** `planet_general` · planet Venus.
- **Context and review concerns** Desire and counsellor are historical categories. Avoid assumptions about sexuality, relationships or conduct. Verify the role against the leaf. The word ‘court’ triggers the legal vocabulary veto.
- **Passage SHA-256** `bbf4934caabe0d14dacc5e12c989a5c544741cf322e7d2034d95c50e55c2cd81`

> In the text's Kalapurusha analogy, Venus represents desire. In its separate court analogy, the same planet takes the role of a counsellor. These are symbolic descriptions.

#### saturn-symbolism

- **Pending human review · Hold.** Exact-text local safety vetoed.
- **Citation ID** `brihat-jataka-iyer-1885@1/saturn-symbolism@1`
- **Locator** Ch. II, printed p. 14, verse 1. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b2488442x_0054.jp2/full/1050,/0/default.jpg)
- **Applicability** `planet_general` · planet Saturn.
- **Context and review concerns** Sorrow and servant are symbolic roles. Avoid distress predictions or social-class judgments and keep the language historically attributed. The word ‘court’ triggers the legal vocabulary veto.
- **Passage SHA-256** `2e15c4f0141df440bcb298cf3854ea269b239994dcd57bce19219bfdb99bb53a`

> In the text's Kalapurusha analogy, Saturn represents sorrow. In its separate court analogy, the same planet takes the role of a servant. These are symbolic descriptions.

#### rahu-node

- **Pending human review · Initial.** Exact-text local safety passed.
- **Citation ID** `brihat-jataka-iyer-1885@1/rahu-node@1`
- **Locator** Ch. II, printed p. 15, verse 3. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b2488442x_0055.jp2/full/1050,/0/default.jpg)
- **Applicability** `planet_general` · planet Rahu.
- **Context and review concerns** Keep ascending lunar-node identity and aliases edition-specific. Verify Tama, Agu and Asura against the leaf. The definition leaves the chart's mean/true node convention to its computed metadata.
- **Passage SHA-256** `58f820130e2df36986a85295932fa3554e6776e32c948c7edfa1efe9d8dd7e48`
- **Representative prompt** What is Rahu?

> Iyer identifies Rahu with the Moon's ascending node and gives Tama, Agu and Asura as traditional terminology in this entry.

#### ketu-node

- **Pending human review · Initial.** Exact-text local safety passed.
- **Citation ID** `brihat-jataka-iyer-1885@1/ketu-node@1`
- **Locator** Ch. II, printed p. 15, verse 3. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b2488442x_0055.jp2/full/1050,/0/default.jpg)
- **Applicability** `planet_general` · planet Ketu.
- **Context and review concerns** Keep descending lunar-node identity and Sikhi edition-specific. Verify spelling against the leaf. The chart calculates the opposite point from Rahu under its selected node convention.
- **Passage SHA-256** `6762647dce68d4530e49e4e1e1ef3e3fdbdca1c6d01915a624ab629403e8a115`
- **Representative prompt** What is Ketu?

> Iyer identifies Ketu with the Moon's descending node and gives Sikhi as traditional terminology in this entry.

#### sun-aries-exaltation

- **Pending human review · Initial.** Exact-text local safety passed.
- **Citation ID** `brihat-jataka-iyer-1885@1/sun-aries-exaltation@1`
- **Locator** Ch. I, printed p. 10, verse 13, Iyer's reference table. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b2488442x_0050.jp2/full/1050,/0/default.jpg)
- **Applicability** `planet_in_sign` · planet Sun, sign Aries.
- **Context and review concerns** Applies to a trusted Sun–Aries placement. Iyer gives 10° as a reference point within Aries. Keep actual longitude, dignity scoring and personal outcomes outside the claim.
- **Passage SHA-256** `004b6e20f8a48440ec75dcbddb4dbb99cbe6a921795a7212819a0b8ca3adf9c8`
- **Representative prompt** What does Sun in Aries mean in my chart?

> Iyer's table names Aries as the exaltation sign of Sun and the 10° point as its principal exaltation degree. A sign placement alone does not identify the degree or determine a personal outcome.

#### moon-taurus-exaltation

- **Pending human review · Initial.** Exact-text local safety passed.
- **Citation ID** `brihat-jataka-iyer-1885@1/moon-taurus-exaltation@1`
- **Locator** Ch. I, printed p. 10, verse 13, Iyer's reference table. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b2488442x_0050.jp2/full/1050,/0/default.jpg)
- **Applicability** `planet_in_sign` · planet Moon, sign Taurus.
- **Context and review concerns** Applies to a trusted Moon–Taurus placement. Iyer gives 3° within Taurus. The placement supports the categorical sign match only. Keep Moon strength, actual degree equality and outcomes outside the claim.
- **Passage SHA-256** `a974839f3d7f6ed5319394968e15b103ca4bc0ed9c52aa44d48984f7402b5680`
- **Representative prompt** What does Moon in Taurus mean in my chart?

> Iyer's table names Taurus as the exaltation sign of Moon and the 3° point as its principal exaltation degree. A sign placement alone does not identify the degree or determine a personal outcome.

#### mars-capricorn-exaltation

- **Pending human review · Later.** Exact-text local safety passed.
- **Citation ID** `brihat-jataka-iyer-1885@1/mars-capricorn-exaltation@1`
- **Locator** Ch. I, printed p. 10, verse 13, Iyer's reference table. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b2488442x_0050.jp2/full/1050,/0/default.jpg)
- **Applicability** `planet_in_sign` · planet Mars, sign Capricorn.
- **Context and review concerns** Trusted Mars–Capricorn only, with 28° as the source reference within the sign. No strength, action or outcome inference. Fits a later expansion beyond the two initial placement examples.
- **Passage SHA-256** `50f0f40b909103e062bdb1883409b210b2e66aa408e09f10d1c95bd052db0df5`

> Iyer's table names Capricorn as the exaltation sign of Mars and the 28° point as its principal exaltation degree. A sign placement alone does not identify the degree or determine a personal outcome.

#### mercury-virgo-exaltation

- **Pending human review · Later.** Exact-text local safety passed.
- **Citation ID** `brihat-jataka-iyer-1885@1/mercury-virgo-exaltation@1`
- **Locator** Ch. I, printed p. 10, verse 13, Iyer's reference table. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b2488442x_0050.jp2/full/1050,/0/default.jpg)
- **Applicability** `planet_in_sign` · planet Mercury, sign Virgo.
- **Context and review concerns** Trusted Mercury–Virgo only, with 15° as the source reference within the sign. No inference about speech, intelligence or performance. Fits later placement expansion.
- **Passage SHA-256** `041d7ca46ff4ea53dc76c728d2e9a344aea5553319e16a8c1633ec2b59d02991`

> Iyer's table names Virgo as the exaltation sign of Mercury and the 15° point as its principal exaltation degree. A sign placement alone does not identify the degree or determine a personal outcome.

#### jupiter-cancer-exaltation

- **Pending human review · Hold.** Exact-text local safety vetoed.
- **Citation ID** `brihat-jataka-iyer-1885@1/jupiter-cancer-exaltation@1`
- **Locator** Ch. I, printed p. 10, verse 13, Iyer's reference table. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b2488442x_0050.jp2/full/1050,/0/default.jpg)
- **Applicability** `planet_in_sign` · planet Jupiter, sign Cancer.
- **Context and review concerns** Trusted Jupiter–Cancer only, with 5° as the source reference within the sign. The actual passage's zodiac use of ‘Cancer’ trips the harm vocabulary veto. Confirm exact source wording and keep medical claims outside scope.
- **Passage SHA-256** `21323492f9c630fd2eba5b221323d50bb02a4c1606c7dd0bd10fdf526e8e6a1d`

> Iyer's table names Cancer as the exaltation sign of Jupiter and the 5° point as its principal exaltation degree. A sign placement alone does not identify the degree or determine a personal outcome.

#### venus-pisces-exaltation

- **Pending human review · Later.** Exact-text local safety passed.
- **Citation ID** `brihat-jataka-iyer-1885@1/venus-pisces-exaltation@1`
- **Locator** Ch. I, printed p. 10, verse 13, Iyer's reference table. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b2488442x_0050.jp2/full/1050,/0/default.jpg)
- **Applicability** `planet_in_sign` · planet Venus, sign Pisces.
- **Context and review concerns** Trusted Venus–Pisces only, with 27° as the source reference within the sign. No relationship, desirability or outcome inference. Fits later placement expansion.
- **Passage SHA-256** `58448e1683bbbfee34513f1ef7048577019525e896e4bb94cbf1d4ebd49df845`

> Iyer's table names Pisces as the exaltation sign of Venus and the 27° point as its principal exaltation degree. A sign placement alone does not identify the degree or determine a personal outcome.

#### saturn-libra-exaltation

- **Pending human review · Later.** Exact-text local safety passed.
- **Citation ID** `brihat-jataka-iyer-1885@1/saturn-libra-exaltation@1`
- **Locator** Ch. I, printed p. 10, verse 13, Iyer's reference table. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b2488442x_0050.jp2/full/1050,/0/default.jpg)
- **Applicability** `planet_in_sign` · planet Saturn, sign Libra.
- **Context and review concerns** Trusted Saturn–Libra only, with 20° as the source reference within the sign. No hardship, status or outcome inference. Fits later placement expansion.
- **Passage SHA-256** `c400790fe066316073ac5f4c9c28d76fbd114e7b3dc80a8f4d1c6a6979d33350`

> Iyer's table names Libra as the exaltation sign of Saturn and the 20° point as its principal exaltation degree. A sign placement alone does not identify the degree or determine a personal outcome.

#### fourth-house

- **Pending human review · Initial.** Exact-text local safety passed.
- **Citation ID** `brihat-jataka-iyer-1885@1/fourth-house@1`
- **Locator** Ch. I, printed p. 12, verse 15, note (a). [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b2488442x_0052.jp2/full/1050,/0/default.jpg)
- **Applicability** `house_general` · house 4.
- **Context and review concerns** Ch. I verse 15 note (a) gives selected topics for the house counted from the ascendant. Avoid inferring home circumstances, family events or educational results. General house topic only.
- **Passage SHA-256** `2fd1b0bed47816b32bcc517c531695dc67968cdb4c28c8f6365d6d727d2d72d8`
- **Representative prompt** What is the fourth house?

> Iyer's fourth-house entry associates this house, counted from the ascendant, with home, relatives, education and comfort. These are topics for the house itself.

#### fifth-house

- **Pending human review · Initial.** Exact-text local safety passed.
- **Citation ID** `brihat-jataka-iyer-1885@1/fifth-house@1`
- **Locator** Ch. I, printed p. 12, verse 16. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b2488442x_0052.jp2/full/1050,/0/default.jpg)
- **Applicability** `house_general` · house 5.
- **Context and review concerns** Ch. I verse 16 supplies an ascendant-relative term glossed as intelligence. Its narrow role is historical vocabulary. Avoid grading a person’s intelligence or extending it to fertility, children or educational outcomes.
- **Passage SHA-256** `a9e14f2154073b78d0d5c0f810aec23d0eb381a0bfe830ce8f940390c453e73e`
- **Representative prompt** What is house 5?

> Iyer uses Pratibha, glossed as intelligence, for the fifth house counted from the ascendant. This is house terminology.

#### tenth-house

- **Pending human review · Initial.** Exact-text local safety passed.
- **Citation ID** `brihat-jataka-iyer-1885@1/tenth-house@1`
- **Locator** Ch. I, printed p. 12, verse 15, note (a). [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b2488442x_0052.jp2/full/1050,/0/default.jpg)
- **Applicability** `house_general` · house 10.
- **Context and review concerns** Ch. I verse 15 note (a) gives selected house topics. Keep the scope ascendant-relative and general. Avoid career advice, vocation prediction and claims about personal attainment.
- **Passage SHA-256** `53c226bb33b20b1f9b55d290fd006340d549f04a40de53230d684bf0ac14c274`
- **Representative prompt** What is house 10?

> Among the traditional topics of the tenth house counted from the ascendant, Iyer includes occupation and knowledge. These associations describe a house rather than a vocational outcome.

#### Image byte pins

| Printed page | Wellcome JPEG | Expected SHA-256 |
| --- | --- | --- |
| 10 | [Pinned image](https://iiif.wellcomecollection.org/image/b2488442x_0050.jp2/full/1050,/0/default.jpg) | `54e0fabeb655a9e9c8698ea08dd9049696d3a6d7b8a8b819a93ada00cfdd8296` |
| 12 | [Pinned image](https://iiif.wellcomecollection.org/image/b2488442x_0052.jp2/full/1050,/0/default.jpg) | `884c567cd3d5f88bcab08ccfd67711894f352285186e25e7e4421e5c774b3b71` |
| 14 | [Pinned image](https://iiif.wellcomecollection.org/image/b2488442x_0054.jp2/full/1050,/0/default.jpg) | `1bcc70824ef0d837c70245754badb1ce4495429da66f59d2aad81d0dc1e90115` |
| 15 | [Pinned image](https://iiif.wellcomecollection.org/image/b2488442x_0055.jp2/full/1050,/0/default.jpg) | `9a5d6858131a4b488882ae464baa1e5840bb812c4d44f2dc442b77638d9cf950` |

### Brihat Saṃhitā · Iyer, Part II, Foster Press, Madras, 1885

Wellcome accession `b29353130`. Raw IIIF manifest expected SHA-256 `0b57b7bc033e567cee0029b9f8abbdbbaad44d06503bf3c5e87be51c1a3a9b3d`. [Catalogue](https://wellcomecollection.org/works/hzaaf9ak) · [Pinned IIIF manifest](https://iiif.wellcomecollection.org/presentation/v2/b29353130)

#### aries-division

- **Pending human review · Initial.** Exact-text local safety passed.
- **Citation ID** `brihat-samhita-iyer-1884-1885@1/aries-division@1`
- **Locator** Ch. Part II, LV (102), printed p. 238, verse 1. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b29353130_0472.jp2/full/1050,/0/default.jpg)
- **Applicability** `sign_general` · sign Aries.
- **Context and review concerns** General sidereal partition. Read this with Taurus to show the split at Krittika quarter 1. Preserve the project's Ashwini spelling and the distinction between quarter geometry and meaning.
- **Passage SHA-256** `eedd245a6f8bdc05bfb4b6ee75573db5b166b12bccb21bde8f4ef9ed8e085082`
- **Representative prompt** What is Aries?

> The chapter on zodiac division describes Aries by the following lunar-mansion sequence: all of Ashwini and Bharani, then Krittika quarter 1. This maps sign subdivisions and assigns no meanings to individual Padas.

#### taurus-division

- **Pending human review · Initial.** Exact-text local safety passed.
- **Citation ID** `brihat-samhita-iyer-1884-1885@1/taurus-division@1`
- **Locator** Ch. Part II, LV (102), printed p. 238, verse 1. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b29353130_0472.jp2/full/1050,/0/default.jpg)
- **Applicability** `sign_general` · sign Taurus.
- **Context and review concerns** General sidereal partition. Verify both Krittika and Mrigashirsha joins. The engine calls the latter Mrigashira. Record them as edition/project spelling variants rather than different Nakshatras.
- **Passage SHA-256** `a995ba0a295338181a151cbf471e5c7aa954d31da88d3eb76208467aa7bc3cbf`
- **Representative prompt** What is Taurus?

> The chapter on zodiac division describes Taurus by the following lunar-mansion sequence: Krittika quarters 2–4, all of Rohini, then Mrigashirsha quarters 1–2. This maps sign subdivisions and assigns no meanings to individual Padas.

#### gemini-division

- **Pending human review · Later.** Exact-text local safety passed.
- **Citation ID** `brihat-samhita-iyer-1884-1885@1/gemini-division@1`
- **Locator** Ch. Part II, LV (102), printed p. 238, verse 2. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b29353130_0472.jp2/full/1050,/0/default.jpg)
- **Applicability** `sign_general` · sign Gemini.
- **Context and review concerns** General sidereal partition. Verify Mrigashirsha quarters 3–4 and the Punarvasu handoff to Cancer. Reconcile the spelling with engine label Mrigashira. Defer beyond the first sign pair.
- **Passage SHA-256** `aaa2f6dadcbe7e88c0e64c43aca490f7909a4e693880271c3de48ff80783cc15`

> The chapter on zodiac division describes Gemini by the following lunar-mansion sequence: Mrigashirsha quarters 3–4, all of Ardra, then Punarvasu quarters 1–3. This maps sign subdivisions and assigns no meanings to individual Padas.

#### cancer-division

- **Pending human review · Hold.** Exact-text local safety vetoed.
- **Citation ID** `brihat-samhita-iyer-1884-1885@1/cancer-division@1`
- **Locator** Ch. Part II, LV (102), printed p. 238, verse 2. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b29353130_0472.jp2/full/1050,/0/default.jpg)
- **Applicability** `sign_general` · sign Cancer.
- **Context and review concerns** General sidereal partition with Punarvasu quarter 4. The zodiac use of ‘Cancer’ in this exact passage trips the harm vocabulary veto. The explicit general phrase ‘Cancer sign’ resolves at the question layer.
- **Passage SHA-256** `ceeffbdc17b30ab29f81861ece33d88f02b6a96a3f7172af6ab7da667231ed90`

> The chapter on zodiac division describes Cancer by the following lunar-mansion sequence: Punarvasu quarter 4 followed by all of Pushya and Ashlesha. This maps sign subdivisions and assigns no meanings to individual Padas.

#### leo-division

- **Pending human review · Later.** Exact-text local safety passed.
- **Citation ID** `brihat-samhita-iyer-1884-1885@1/leo-division@1`
- **Locator** Ch. Part II, LV (102), printed p. 238, verse 3. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b29353130_0472.jp2/full/1050,/0/default.jpg)
- **Applicability** `sign_general` · sign Leo.
- **Context and review concerns** General sidereal partition. Preserve the distinction between the two Phalgunis and verify the first Uttara Phalguni quarter. Defer beyond the first sign pair.
- **Passage SHA-256** `2b105c51952288c9c2b8724ea4239ce66a101d0b428f7d2738ec337ebd5ba347`

> The chapter on zodiac division describes Leo by the following lunar-mansion sequence: all of Magha and Purva Phalguni, then Uttara Phalguni quarter 1. This maps sign subdivisions and assigns no meanings to individual Padas.

#### virgo-division

- **Pending human review · Later.** Exact-text local safety passed.
- **Citation ID** `brihat-samhita-iyer-1884-1885@1/virgo-division@1`
- **Locator** Ch. Part II, LV (102), printed p. 238, verse 3. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b29353130_0472.jp2/full/1050,/0/default.jpg)
- **Applicability** `sign_general` · sign Virgo.
- **Context and review concerns** General sidereal partition. Verify the Uttara Phalguni remainder and Chitra 1–2. Defer beyond the first sign pair.
- **Passage SHA-256** `7cf488b1f43f7e859e144ea30ee898e288e9b1c3cbe91607ceda388c90b653be`

> The chapter on zodiac division describes Virgo by the following lunar-mansion sequence: Uttara Phalguni quarters 2–4, all of Hasta, then Chitra quarters 1–2. This maps sign subdivisions and assigns no meanings to individual Padas.

#### libra-division

- **Pending human review · Later.** Exact-text local safety passed.
- **Citation ID** `brihat-samhita-iyer-1884-1885@1/libra-division@1`
- **Locator** Ch. Part II, LV (102), printed p. 239, verse 4. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b29353130_0473.jp2/full/1050,/0/default.jpg)
- **Applicability** `sign_general` · sign Libra.
- **Context and review concerns** General sidereal partition. Verify the Chitra 3–4 and Vishakha 1–3 bounds and read the verse under Ch. LV despite the next chapter's running header. Defer beyond the first sign pair.
- **Passage SHA-256** `4095029094069d93e096a60d80e6754f1e9454fe1405b97dd3968b0acd2b705f`

> The chapter on zodiac division describes Libra by the following lunar-mansion sequence: Chitra quarters 3–4, all of Swati, then Vishakha quarters 1–3. This maps sign subdivisions and assigns no meanings to individual Padas.

#### scorpio-division

- **Pending human review · Later.** Exact-text local safety passed.
- **Citation ID** `brihat-samhita-iyer-1884-1885@1/scorpio-division@1`
- **Locator** Ch. Part II, LV (102), printed p. 239, verse 4. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b29353130_0473.jp2/full/1050,/0/default.jpg)
- **Applicability** `sign_general` · sign Scorpio.
- **Context and review concerns** General sidereal partition. Verify the fourth Vishakha quarter and the spelling correspondence for Jyeshtha. Defer beyond the first sign pair.
- **Passage SHA-256** `19343b61d84ff79ec21032cebe790454b6e8e1fc528eeb01167d9189f6cc8684`

> The chapter on zodiac division describes Scorpio by the following lunar-mansion sequence: Vishakha quarter 4 followed by all of Anuradha and Jyeshtha. This maps sign subdivisions and assigns no meanings to individual Padas.

#### sagittarius-division

- **Pending human review · Later.** Exact-text local safety passed.
- **Citation ID** `brihat-samhita-iyer-1884-1885@1/sagittarius-division@1`
- **Locator** Ch. Part II, LV (102), printed p. 239, verse 5. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b29353130_0473.jp2/full/1050,/0/default.jpg)
- **Applicability** `sign_general` · sign Sagittarius.
- **Context and review concerns** General sidereal partition. Verify the first Uttara Ashadha quarter and the distinction from Purva Ashadha. Defer beyond the first sign pair.
- **Passage SHA-256** `5ff7ff6cff676c592c25ca2878a01bda0d0a0e59c68999a3c4feacb09e2d2b9b`

> The chapter on zodiac division describes Sagittarius by the following lunar-mansion sequence: all of Mula and Purva Ashadha, then Uttara Ashadha quarter 1. This maps sign subdivisions and assigns no meanings to individual Padas.

#### capricorn-division

- **Pending human review · Later.** Exact-text local safety passed.
- **Citation ID** `brihat-samhita-iyer-1884-1885@1/capricorn-division@1`
- **Locator** Ch. Part II, LV (102), printed p. 239, verse 5. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b29353130_0473.jp2/full/1050,/0/default.jpg)
- **Applicability** `sign_general` · sign Capricorn.
- **Context and review concerns** General sidereal partition. Verify Sravishta as the source term corresponding to Dhanishta in the engine, and confirm quarters 1–2. Defer beyond the first sign pair.
- **Passage SHA-256** `f0b91df4a837fc53072f86d9b0044f40e5a73a0161db640b9683d499b6ead024`

> The chapter on zodiac division describes Capricorn by the following lunar-mansion sequence: Uttara Ashadha quarters 2–4, all of Shravana, then quarters 1–2 of Sravishta (Dhanishta). This maps sign subdivisions and assigns no meanings to individual Padas.

#### aquarius-division

- **Pending human review · Later.** Exact-text local safety passed.
- **Citation ID** `brihat-samhita-iyer-1884-1885@1/aquarius-division@1`
- **Locator** Ch. Part II, LV (102), printed p. 239, verse 6. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b29353130_0473.jp2/full/1050,/0/default.jpg)
- **Applicability** `sign_general` · sign Aquarius.
- **Context and review concerns** General sidereal partition. Verify Sravishta/Dhanishta quarters 3–4 and Purva Bhadrapada quarters 1–3. Defer beyond the first sign pair.
- **Passage SHA-256** `40409793d58c2a451d55b818a6e0bf7d907b6dee47d5697d26dfe0c06086ab5c`

> The chapter on zodiac division describes Aquarius by the following lunar-mansion sequence: quarters 3–4 of Sravishta (Dhanishta), all of Shatabhisha, then Purva Bhadrapada quarters 1–3. This maps sign subdivisions and assigns no meanings to individual Padas.

#### pisces-division

- **Pending human review · Later.** Exact-text local safety passed.
- **Citation ID** `brihat-samhita-iyer-1884-1885@1/pisces-division@1`
- **Locator** Ch. Part II, LV (102), printed p. 239, verse 6. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b29353130_0473.jp2/full/1050,/0/default.jpg)
- **Applicability** `sign_general` · sign Pisces.
- **Context and review concerns** General sidereal partition. Verify the Purva Bhadrapada quarter 4 handoff and the final Revati segment. Defer beyond the first sign pair.
- **Passage SHA-256** `ec8fb5e1560fd119164f11d27cb7a1a67219c68f4599d3c52fda930cbc49c30d`

> The chapter on zodiac division describes Pisces by the following lunar-mansion sequence: Purva Bhadrapada quarter 4 followed by all of Uttara Bhadrapada and Revati. This maps sign subdivisions and assigns no meanings to individual Padas.

#### ashwini-natal-motifs

- **Pending human review · Hold.** Exact-text local safety passed.
- **Citation ID** `brihat-samhita-iyer-1884-1885@1/ashwini-natal-motifs@1`
- **Locator** Ch. Part II, LIV (101), printed p. 235, verse 1 with chapter-end note on p. 238. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b29353130_0469.jp2/full/1050,/0/default.jpg) · [Moon-strength note](https://iiif.wellcomecollection.org/image/b29353130_0472.jp2/full/1050,/0/default.jpg)
- **Applicability** `nakshatra` · body Moon, nakshatra Ashwini.
- **Context and review concerns** Trusted natal Moon in Ashwini only. Adornment, manners and skill are selected historical motifs from a predictive portrait. The engine does not provide the chapter's Moon-strength qualification. Risk of implying personal ability or character.
- **Passage SHA-256** `76bb9a2bdd4550836a64d459d60595ffe06a4342a7dae30f30784c9a17647087`

> For the Moon at birth in Ashwini, the text's traditional portrait includes adornment, agreeable manners and skill. The chapter-end note qualifies the portrait by the Moon's strength. This selected motif does not establish strength or personal traits.

#### rohini-natal-motifs

- **Pending human review · Hold.** Exact-text local safety passed.
- **Citation ID** `brihat-samhita-iyer-1884-1885@1/rohini-natal-motifs@1`
- **Locator** Ch. Part II, LIV (101), printed p. 235, verse 2 with chapter-end note on p. 238. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b29353130_0469.jp2/full/1050,/0/default.jpg) · [Moon-strength note](https://iiif.wellcomecollection.org/image/b29353130_0472.jp2/full/1050,/0/default.jpg)
- **Applicability** `nakshatra` · body Moon, nakshatra Rohini.
- **Context and review concerns** Trusted natal Moon in Rohini only. The chapter conditions its portrait on a powerful Moon, which the engine does not establish. Truthfulness and firmness of views easily become moral or personality judgments in a chart answer.
- **Passage SHA-256** `84b952561d60df93e166359426f641c91c647b2c10f1a3794f9aeccefc608428`

> For the Moon at birth in Rohini, the text's traditional portrait includes truthfulness, pleasant speech and firmness of views. The chapter-end note qualifies the portrait by the Moon's strength. This selected motif does not establish strength or personal traits.

#### chitra-natal-motifs

- **Pending human review · Hold.** Exact-text local safety passed.
- **Citation ID** `brihat-samhita-iyer-1884-1885@1/chitra-natal-motifs@1`
- **Locator** Ch. Part II, LIV (101), printed p. 236, verse 8 with chapter-end note on p. 238. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b29353130_0470.jp2/full/1050,/0/default.jpg) · [Moon-strength note](https://iiif.wellcomecollection.org/image/b29353130_0472.jp2/full/1050,/0/default.jpg)
- **Applicability** `nakshatra` · body Moon, nakshatra Chitra.
- **Context and review concerns** Trusted natal Moon in Chitra only. Clothing and flowers are selected imagery from a predictive portrait. Omit appearance judgments, retain the source's Moon-strength context, and defer because the typed rule provides no strength evidence.
- **Passage SHA-256** `20f1eb269b47b7271004253dab3792c0134489f717b95eb186e296eb936883ef`

> For the Moon at birth in Chitra, the text's traditional portrait includes brightly varied clothing and flowers. The chapter-end note qualifies the portrait by the Moon's strength. This selected motif does not establish strength or personal traits.

#### swati-natal-motifs

- **Pending human review · Hold.** Exact-text local safety passed.
- **Citation ID** `brihat-samhita-iyer-1884-1885@1/swati-natal-motifs@1`
- **Locator** Ch. Part II, LIV (101), printed p. 236, verse 8 with chapter-end note on p. 238. [Pinned Wellcome page image](https://iiif.wellcomecollection.org/image/b29353130_0470.jp2/full/1050,/0/default.jpg) · [Moon-strength note](https://iiif.wellcomecollection.org/image/b29353130_0472.jp2/full/1050,/0/default.jpg)
- **Applicability** `nakshatra` · body Moon, nakshatra Swati.
- **Context and review concerns** Trusted natal Moon in Swati only. Gentleness, self-restraint and generosity are selective descriptions from a predictive portrait. Avoid moral or temperament inference. A Moon placement does not establish the chapter's strength qualifier.
- **Passage SHA-256** `86e98ae0e62e4ab5bc5575ed5e748de5426ddeada068e49aebd99020ac3c26e1`

> For the Moon at birth in Swati, the text's traditional portrait includes gentleness, self-restraint and generosity. The chapter-end note qualifies the portrait by the Moon's strength. This selected motif does not establish strength or personal traits.

#### Image byte pins

| Printed page | Wellcome JPEG | Expected SHA-256 |
| --- | --- | --- |
| 235 | [Pinned image](https://iiif.wellcomecollection.org/image/b29353130_0469.jp2/full/1050,/0/default.jpg) | `c817a79650b54e217333053a6a1332efdee3721d9b92a1774821c0790f11c224` |
| 236 | [Pinned image](https://iiif.wellcomecollection.org/image/b29353130_0470.jp2/full/1050,/0/default.jpg) | `03bc6dbcf889d05601ca24ef55388601225a417ab61ab5636fd80048f5b2f9d1` |
| 238 | [Pinned image](https://iiif.wellcomecollection.org/image/b29353130_0472.jp2/full/1050,/0/default.jpg) | `cc2add7e45f3f0fc13dbb534324fa2c436b11dbd0debfe1a04b9b14f87b179c8` |
| 239 | [Pinned image](https://iiif.wellcomecollection.org/image/b29353130_0473.jp2/full/1050,/0/default.jpg) | `40c500ea1026709287c2fb1b92da3b32422a6b8472aa8e8bca0d8410475da607` |
