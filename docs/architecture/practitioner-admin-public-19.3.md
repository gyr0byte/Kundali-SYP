# Practitioner, administrator and public experience 19.3

The baseline used the retained production build of `b1af05ed68737f35cf022028c4c12206e2537f98` and synthetic browser fixtures. The assessment covers the public landing page, the practitioner review workspace, and the administrator console and knowledge inspector. It builds on the 19.1 audit and keeps the Observatory Timetable visual system.

| Reproduced issue | Correction |
| --- | --- |
| At 375px a populated review placed the decision form several screens below the submitted claim, chart facts and cited passage. The form carried no visible review reference or shortcut back to the evidence. | Add focusable links between evidence and decision on narrow screens and show the same review ID at both ends. Keep the claim, facts and cited passage in their original sections. The desktop layout retains its evidence and decision columns. |
| Queue startup first fetched a one-item access probe, then fetched the submitted queue at its normal page size. Pressing the already-selected filter could also clear the view without requesting a replacement. | Let the first filtered page establish access and populate the available queue. Keep a selected filter stable when activated again. |
| An administrative confirmation followed by a refreshed list left keyboard focus away from its result. | Focus the existing result message after the request. Give account and application rows semantic row headers and use them to describe their action buttons. The native confirmation still names the target and its consequences. |
| The narrow knowledge inspector placed assessment below the passage list. Selecting a passage kept focus on the list control. | Focus the assessment when the requested passage loads, identify the current passage in the list, and provide a keyboard link back. Inspection still distinguishes the searchable excerpt, the original verbatim text, and its editorial and display approval records. |
| The landing page marked Dasha, transits and source-cited interpretation as planned, although those workflows already exist. Privacy controls had no direct footer link. | Describe the available saved-chart workflows and the assistant's approved-source coverage. Add a localized account-privacy link and improve narrow copy wrapping while keeping the existing sample, CTAs, fonts and framing. |

## Queue request measurement and authorization

| Initial `/review/queue` GETs | Baseline | Updated |
| --- | ---: | ---: |
| Approved practitioner fixture | 2 | 1 |
| Administrator fixture | 2 | 1 |

The shared queue endpoint verifies the current authenticated viewer and approved practitioner standing before returning privacy-minimized summaries. The application sends `status=submitted`, `limit=20`, `offset=0` through the owner-scoped request configuration and validates the complete response before opening the console. Regular-user and off-queue checks retain the lightweight access probe. The initial page belongs to a single workspace visit. Filters, pagination, refresh, retries and later visits make fresh authorized requests. Identity changes and access loss clear or unmount the review state. Browser role determines which actions are presented after authorization. Administrators can inspect a populated practitioner queue through its read-only view.

## Verification evidence

- Targeted synthetic journeys cover the review and assignment lifecycle, decision validation, suspension, session expiry, role denial, practitioner and administrator restrictions, consent withdrawal, administrator confirmations and stale-record protections, audit and review oversight, knowledge approval and publication workflows, exact passage display, and public auth navigation.
- English and Nepali were inspected at 1440, 768, 375 and 320px. A real Chromium 200% zoom fixture exercised the populated practitioner review by keyboard. Targeted axe scans cover the populated review, administrator oversight and landing. Browser checks verify horizontal reflow and collect unexpected browser errors.
- Screenshots: `D:\DevCache\kundali-screenshots\19-3\before\` and `D:\DevCache\kundali-screenshots\19-3\after\`.
- Logs: `D:\DevCache\Kundali\19-3\`. Browser fixtures exercise mocked responses and local rendering. Live authorization and publication infrastructure, additional browser engines and screen-reader testing are outside this verification.
