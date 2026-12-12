# Local Assistant acceptance and publication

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
directory contains the two release manifests, updated worksheet copy,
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
The connected test respects the ten-turn limit and takes over a minute.

```powershell
. ./scripts/env.ps1
$secret = ConvertTo-SecureString -String (Get-Content -Raw D:/DevCache/Kundali/editorial-nepal/secrets.dpapi).Trim()
([Net.NetworkCredential]::new('', $secret).Password | ConvertFrom-Json).accounts.user | node frontend/e2e/editorial-assistant.mjs
D:/DevCache/Kundali/editorial-nepal/local.ps1 -Action Stop
```

**Next batch.** Start with Venus on the same leaf. Obtain separate acceptance,
translation confirmation, scope and local rights for the two exact texts.
Reuse the Jātaka drafts and check supersession before publication. For the
other 14 pairs, review the four earlier English display records and their
Nepali counterparts separately, check the Saṃhitā edition independently,
and keep the nine original pairs on the genuine author and candidate path
above. No approval transfers from Mercury or Jupiter.
