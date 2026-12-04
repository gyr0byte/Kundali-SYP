# Kundali 15.4C shortlist review

The final v1 manifests contain seven Jātaka and two Saṃhitā passages. The operator imported these shortlist manifests. Each shares a `source_id@version` with its original research manifest and has different immutable manifest bytes. The Taurus paraphrase uses the calculation engine’s spelling. The citation IDs and typed applicability carry forward from the original assessment.

## Live publication and verification

The operator completed two source rights clearances, nine editorial approvals,
nine exact-text display approvals and publication of both v1 releases.
Authorization covers controlled academic demonstration in Nepal with
Singapore-hosted storage. Worldwide distribution has yet to be cleared.
The recorded distribution restriction provides no technical geofence.

The operator’s read-only PostgreSQL verifier exited 0 under
`kundali_dev_app`. The transaction was read-only and the Psycopg client
reported TLS via `pgconn.ssl_in_use`. It verified 2 enabled, rights-cleared
sources, 9 editorially approved chunks, 9 active display approvals,
0 embedding builds and 0 vectors. Both canonical manifest digests matched.
All nine citation identities, language and version bindings and exact text
hashes matched, and all nine passed production retrieval. The imported
chunk set contained only the shortlist.

The authenticated browser returned HTTP 200 and `Cache-Control: no-store`
for Rahu, Ketu, the fourth, fifth and tenth houses, Aries and Taurus in
English, and for Rahu and Taurus in Nepali. All responses matched the
approved passage and citation attribution. The optional `approved_passage`
field lets the renderer keep localized framing separate from the exact
English text with `lang="en"`, a localized source-language label and
Kundali paraphrase credit. Representative responses fit at 1440, 375 and
320 px with no horizontal overflow, page errors or console errors. The
development badge partly overlaps the review button in the mobile capture.
Saved-chart HTTP and browser checks for Sun in Aries and Moon in Taurus
are deferred to 15.5. Broader intent vocabulary is deferred to milestone 18.

### Operator-supplied reference identifiers

These identifiers document the operator's workflow. Their persisted values
were outside the independent read-only verification.

| Release | Rights clearance | Publication |
| --- | --- | --- |
| Jātaka v1 | `KUNDALI-RIGHTS-BJ-V1-20261204` | `PUB-BJ-V1-20261204` |
| Saṃhitā v1 | `KUNDALI-RIGHTS-BS-V1-20261204` | `PUB-BS-V1-20261204` |

| Passage | Editorial approval | Exact-text display approval |
| --- | --- | --- |
| `rahu-node` | `ED-BJ-01-20261204` | `DISP-BJ-01-20261204` |
| `ketu-node` | `ED-BJ-02-20261204` | `DISP-BJ-02-20261204` |
| `sun-aries-exaltation` | `ED-BJ-03-20261204` | `DISP-BJ-03-20261204` |
| `moon-taurus-exaltation` | `ED-BJ-04-20261204` | `DISP-BJ-04-20261204` |
| `fourth-house` | `ED-BJ-05-20261204` | `DISP-BJ-05-20261204` |
| `fifth-house` | `ED-BJ-06-20261204` | `DISP-BJ-06-20261204` |
| `tenth-house` | `ED-BJ-07-20261204` | `DISP-BJ-07-20261204` |
| `aries-division` | `ED-BS-01-20261204` | `DISP-BS-01-20261204` |
| `taurus-division` | `ED-BS-02-20261204` | `DISP-BS-02-20261204` |

## Source and scan evidence

| Edition | Commons PDF leaves visually checked | Wellcome evidence |
| --- | --- | --- |
| N. Chidambaram Iyer’s English *The Brihat Jataka of Varaha Mihira*, Foster Press, Madras, 1885. Accession `b2488442x`. | Leaf 5 confirms the translator and imprint. Leaf 49 opens Ch. I verse 13. Leaves 50, 52 and 55 show printed pp. 10, 12 and 15. The Commons PDF has 292 leaves and its SHA-1 matches the Commons record. [Commons scan](https://commons.wikimedia.org/wiki/File:The_Brihat_jataka_of_Varaha_Mihira_%28IA_b2488442x%29.pdf) | Catalogue and IIIF identify the same edition and map the candidate pages. The exact Wellcome JPEG for printed p. 11 confirms where verse 15 and note (a) begin. [Catalogue](https://wellcomecollection.org/works/afmgm695) · [IIIF manifest](https://iiif.wellcomecollection.org/presentation/v2/b2488442x) · [Printed p. 11](https://iiif.wellcomecollection.org/image/b2488442x_0051.jp2/full/1050,/0/default.jpg) |
| N. Chidambaram Iyer’s English *The Brihat Samhita of Varaha Mihira*, South Indian Press, Madura, 1884 (Part I), and Foster Press, Madras, 1885 (Part II). Accession `b29353130`. | Leaf 5 shows the translator and 1884 imprint. Leaf 235 opens Part II. Leaf 472 is printed p. 238 and shows Ch. LV (102), verse 1. The PDF has 496 leaves. [Commons scan](https://commons.wikimedia.org/wiki/File:The_B%E1%B9%9Bihat_sa%E1%B9%83hit%C3%A2_of_Varaha_Mihira_%28IA_b29353130%29.pdf) | Wellcome’s catalogue supplies the Part II imprint. Its IIIF canvas confirms p. 238. [Catalogue](https://wellcomecollection.org/works/hzaaf9ak) · [IIIF manifest](https://iiif.wellcomecollection.org/presentation/v2/b29353130) |

The relevant passages, printed page numbers and page layout agree visually between the Commons PDF leaves and the exact Wellcome JPEGs retrieved on 4 December 2026. Hashing the cached bytes and comparing them with both manifest sets confirmed that both IIIF JSON files and all four shortlisted JPEGs match their pins. The earlier report of three Jātaka JPEG mismatches was incorrect. The Commons scans provide independent visual evidence.

| Exact Wellcome JPEG | Cached SHA-256, equal to both the original and proposed pins |
| --- | --- |
| [Jātaka p. 10](https://iiif.wellcomecollection.org/image/b2488442x_0050.jp2/full/1050,/0/default.jpg) | `54e0fabeb655a9e9c8698ea08dd9049696d3a6d7b8a8b819a93ada00cfdd8296` |
| [Jātaka p. 12](https://iiif.wellcomecollection.org/image/b2488442x_0052.jp2/full/1050,/0/default.jpg) | `884c567cd3d5f88bcab08ccfd67711894f352285186e25e7e4421e5c774b3b71` |
| [Jātaka p. 15](https://iiif.wellcomecollection.org/image/b2488442x_0055.jp2/full/1050,/0/default.jpg) | `9a5d6858131a4b488882ae464baa1e5840bb812c4d44f2dc442b77638d9cf950` |
| [Saṃhitā p. 238](https://iiif.wellcomecollection.org/image/b29353130_0472.jp2/full/1050,/0/default.jpg) | `cc2add7e45f3f0fc13dbb534324fa2c436b11dbd0debfe1a04b9b14f87b179c8` |

Evidence bytes and local PDF page renders are in `D:\DevCache\Kundali\knowledge-review`. The following SHA-256 values identify the alternate PDFs independently of the Wellcome JPEGs.

- `jataka-commons.pdf` · `37ef57909ba6a168f545e99e469cbbc1337e61a842dafbc5b72da33915ccf1c3`
- `samhita-commons.pdf` · `da048299d5d04bd6294110b6935a75c7fb3eb33b914a60e2ab9e8f57a66b87ea`

## Source rights review

Both catalogue records and retrieved IIIF manifests carry the Public Domain Mark. The scans and catalogues identify Iyer’s English editions. Preserve the Wellcome Collection credit and identify Kundali’s text as paraphrases of the edition. The Public Domain Mark records an assessment with territorial limits. It supplies evidence for the human rights review. [Creative Commons Public Domain Mark](https://creativecommons.org/publicdomain/mark/1.0/)

The March 1892 supplement to *The Theosophist* reports that N. Chidambaram Iyer died on **26 January 1892** and lists both *Brihat Samhita* and *Brihat Jataka* among his English translations. His brother N. Visvanatha Aiyar’s preface to the 1905 second edition corroborates January 1892. The scanned preface was available for verification. The supplied online transcription was inaccessible during this check. The reviewed passages come from the 1884–1885 editions issued during Iyer’s lifetime. [March 1892 supplement, PDF p. 38](https://theosophy.world/sites/default/files/Theosophical%20Publications/The%20Theosophist/1892/theosophist_v13_n06_march_1892.pdf#page=38) · [1905 preface scan, PDF p. 7](https://upload.wikimedia.org/wikipedia/commons/c/c2/The_Brihat_jataka_%28IA_brihatjataka00varaiala%29.pdf#page=7) · [Supplied preface transcription](https://www.chestofbooks.com.stason.org/new-age/astrology/Brihat-Jataka/Preface-To-The-Second-Edition.html)

| Jurisdiction | General term calculation for Iyer’s identified, lifetime-published English text |
| --- | --- |
| Nepal | Copyright Act, 2059 (2002), §14(1) measures the ordinary economic and moral rights term as life plus 50 years computed from the year of death. `1892 + 50 = 1942` is the resulting term year. §15 uses a separate rule for posthumously published material. [Nepal Copyright Act](https://www.wipo.int/wipolex/en/legislation/details/7230) |
| Singapore | Copyright Act 2021, §114(1)(a) uses 70 years from the end of the identified author’s death year for qualifying early-published work. `1892 + 70 = 1962` gives 31 December 1962 under that formula. §115 addresses certain posthumously released works. §§117–119 address separate protections for published editions. [Singapore Copyright Act, §§114–119](https://sso.agc.gov.sg/Act/CA2021?ValidDate=20250901&ViewType=Pdf#page=77) · [Singapore Statutes Online, Part 3](https://sso.agc.gov.sg/Act/CA2021?ProvIds=P13-) |

These calculations apply the general statutory formulas to the named translator and the lifetime editions. The operator's recorded clearance covers the controlled scope above. Review foreign-work eligibility, transitional provisions, later-edition material and applicable attribution or integrity obligations before expanding that scope. Assess digital-surrogate rights separately before serving scans or original excerpts.

## Published v1 manifest digests

| Manifest | Passages | Source-content SHA-256 | Canonical API manifest SHA-256 |
| --- | ---: | --- | --- |
| [Jātaka](knowledge-proposed-releases/brihat-jataka-iyer-1885.json) | 7 | `4434aaeb0d86d97b57823ed841af6e88e4d3dd4a6a3a6e4f3c8dcf29640a9daa` | `2fd14babb3eedb3501996c5ca8f321a13c50a5580e1cf1f7981f48f4b84fe64e` |
| [Saṃhitā](knowledge-proposed-releases/brihat-samhita-iyer-1884-1885.json) | 2 | `62b772c9bcb580f9ee4adbad33c8c83a823a8ee446e4f2c7606bf671b9d74817` | `7be33fa632f684fedb16bef4e22b5b3697eb55a6d82f21ed482b65014828d935` |

The revised Taurus passage has SHA-256 `62de4ad1e6ac2bb9a4f4bfd25edb906ab9b12e9e1ff4a974fc46215b25645d91`. The added rights-evidence links also change both canonical manifest digests.

Both files passed offline parsing with the original IIIF artifact bytes. All nine exact texts passed the existing safety check. The [original 35-candidate assessment](knowledge-candidate-review-15.4c.md) records the nine selected and 26 deferred candidates.

## Passage review evidence

The excerpts are from Iyer’s scanned English edition. The adjacent text is the exact proposed Kundali paraphrase. The two placement interpretations require the stated placement from the authorized chart. Approximate evidence remains conditional and uncertain evidence cannot satisfy the match.

| Candidate and scanned page | Selected original wording | Proposed Kundali paraphrase | Applicability and review concern | Human decision |
| --- | --- | --- | --- | --- |
| `brihat-jataka-iyer-1885@1/rahu-node@1` · Ch. II, p. 15, v. 3 · [Wellcome JPEG](https://iiif.wellcomecollection.org/image/b2488442x_0055.jp2/full/1050,/0/default.jpg) · [Commons leaf 55](https://commons.wikimedia.org/w/index.php?page=55&title=File%3AThe_Brihat_jataka_of_Varaha_Mihira_%28IA_b2488442x%29.pdf) | “Tama (darkness), Agu and Asura” and “ascending node” | Iyer identifies Rahu with the Moon's ascending node and gives Tama, Agu and Asura as traditional terminology in this entry. | `planet_general` · Rahu. Iyer’s aliases are edition-specific. For chart calculation the saved settings specify mean or true node. | Editorial and display approved |
| `brihat-jataka-iyer-1885@1/ketu-node@1` · Ch. II, p. 15, v. 3 · [Wellcome JPEG](https://iiif.wellcomecollection.org/image/b2488442x_0055.jp2/full/1050,/0/default.jpg) · [Commons leaf 55](https://commons.wikimedia.org/w/index.php?page=55&title=File%3AThe_Brihat_jataka_of_Varaha_Mihira_%28IA_b2488442x%29.pdf) | “Sikhi” and “descending node” | Iyer identifies Ketu with the Moon's descending node and gives Sikhi as traditional terminology in this entry. | `planet_general` · Ketu. Iyer’s alias and descending-node definition. The engine computes Ketu opposite the selected Rahu node. | Editorial and display approved |
| `brihat-jataka-iyer-1885@1/sun-aries-exaltation@1` · Ch. I, p. 10, v. 13, Iyer's reference table · [Wellcome JPEG](https://iiif.wellcomecollection.org/image/b2488442x_0050.jp2/full/1050,/0/default.jpg) · [Commons leaf 50](https://commons.wikimedia.org/w/index.php?page=50&title=File%3AThe_Brihat_jataka_of_Varaha_Mihira_%28IA_b2488442x%29.pdf) | Table cells “Sun.”, “Aries.” and “10”. | Iyer's table names Aries as the exaltation sign of Sun and the 10° point as its principal exaltation degree. A sign placement alone does not identify the degree or determine a personal outcome. | `planet_in_sign` · Sun / Aries. Trusted Sun–Aries placement. Treat 10° as Iyer’s reference within Aries. A sign match supplies no exact degree, strength score or outcome. | Editorial and display approved |
| `brihat-jataka-iyer-1885@1/moon-taurus-exaltation@1` · Ch. I, p. 10, v. 13, Iyer's reference table · [Wellcome JPEG](https://iiif.wellcomecollection.org/image/b2488442x_0050.jp2/full/1050,/0/default.jpg) · [Commons leaf 50](https://commons.wikimedia.org/w/index.php?page=50&title=File%3AThe_Brihat_jataka_of_Varaha_Mihira_%28IA_b2488442x%29.pdf) | Table cells “Moon.”, “Taurus.” and “3”. | Iyer's table names Taurus as the exaltation sign of Moon and the 3° point as its principal exaltation degree. A sign placement alone does not identify the degree or determine a personal outcome. | `planet_in_sign` · Moon / Taurus. Trusted Moon–Taurus placement. Treat 3° as Iyer’s reference within Taurus. A sign match supplies no exact degree, Moon-strength finding or outcome. | Editorial and display approved |
| `brihat-jataka-iyer-1885@1/fourth-house@1` · Ch. I, p. 12, v. 15, note (a) · [Wellcome JPEG](https://iiif.wellcomecollection.org/image/b2488442x_0052.jp2/full/1050,/0/default.jpg) · [Commons leaf 52](https://commons.wikimedia.org/w/index.php?page=52&title=File%3AThe_Brihat_jataka_of_Varaha_Mihira_%28IA_b2488442x%29.pdf) | “Relations, education”, “dwelling place” and “comfort” | Iyer's fourth-house entry associates this house, counted from the ascendant, with home, relatives, education and comfort. These are topics for the house itself. | `house_general` · 4. Selected topics from Iyer’s note, counted from the ascendant. Avoid conclusions about a person’s family, education or living circumstances. | Editorial and display approved |
| `brihat-jataka-iyer-1885@1/fifth-house@1` · Ch. I, p. 12, v. 16 · [Wellcome JPEG](https://iiif.wellcomecollection.org/image/b2488442x_0052.jp2/full/1050,/0/default.jpg) · [Commons leaf 52](https://commons.wikimedia.org/w/index.php?page=52&title=File%3AThe_Brihat_jataka_of_Varaha_Mihira_%28IA_b2488442x%29.pdf) | “Pratibha (intelligence)” | Iyer uses Pratibha, glossed as intelligence, for the fifth house counted from the ascendant. This is house terminology. | `house_general` · 5. Historical name and gloss in verse 16. Avoid using the gloss to assess an individual’s intelligence. | Editorial and display approved |
| `brihat-jataka-iyer-1885@1/tenth-house@1` · Ch. I, p. 12, v. 15, note (a) · [Wellcome JPEG](https://iiif.wellcomecollection.org/image/b2488442x_0052.jp2/full/1050,/0/default.jpg) · [Commons leaf 52](https://commons.wikimedia.org/w/index.php?page=52&title=File%3AThe_Brihat_jataka_of_Varaha_Mihira_%28IA_b2488442x%29.pdf) | “Avocation, knowledge” | Among the traditional topics of the tenth house counted from the ascendant, Iyer includes occupation and knowledge. These associations describe a house rather than a vocational outcome. | `house_general` · 10. Selected house topics from Iyer’s note, counted from the ascendant. Avoid career predictions or advice. | Editorial and display approved |
| `brihat-samhita-iyer-1884-1885@1/aries-division@1` · Part II, Ch. LV (102), p. 238, v. 1 · [Wellcome JPEG](https://iiif.wellcomecollection.org/image/b29353130_0472.jp2/full/1050,/0/default.jpg) · [Commons leaf 472](https://commons.wikimedia.org/w/index.php?page=472&title=File%3AThe_B%E1%B9%9Bihat_sa%E1%B9%83hit%C3%A2_of_Varaha_Mihira_%28IA_b29353130%29.pdf) | “asterisms of Aswini, and Bharani and the first quarter of Krittika” | The chapter on zodiac division describes Aries by the following lunar-mansion sequence: all of Ashwini and Bharani, then Krittika quarter 1. This maps sign subdivisions and assigns no meanings to individual Padas. | `sign_general` · Aries. General sign geometry. Aswini appears as Ashwini in Kundali. Quarter boundaries supply no individual Pada meanings. | Editorial and display approved |
| `brihat-samhita-iyer-1884-1885@1/taurus-division@1` · Part II, Ch. LV (102), p. 238, v. 1 · [Wellcome JPEG](https://iiif.wellcomecollection.org/image/b29353130_0472.jp2/full/1050,/0/default.jpg) · [Commons leaf 472](https://commons.wikimedia.org/w/index.php?page=472&title=File%3AThe_B%E1%B9%9Bihat_sa%E1%B9%83hit%C3%A2_of_Varaha_Mihira_%28IA_b29353130%29.pdf) | “last three quarters of Krittika” and “first two quarters of Mrigasirsha” | The chapter on zodiac division describes Taurus by the following lunar-mansion sequence: Krittika quarters 2–4, all of Rohini, then Mrigashira quarters 1–2. This maps sign subdivisions and assigns no meanings to individual Padas. | `sign_general` · Taurus. General sign geometry. The intervening source entry is all of Rohini. Iyer prints Mrigasirsha. The paraphrase uses the engine spelling Mrigashira. | Editorial and display approved |
