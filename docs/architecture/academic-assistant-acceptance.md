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
