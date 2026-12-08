# Celestial Heritage user workspace

R.5 applies the approved [frontend design](../../frontend/DESIGN.md) to the production user layout. `/user` owns the birth chart, birth profiles and settings views. `/user/transits`, `/user/notifications`, `/user/reviews` and `/user/assistant` keep the same shared navigation and chart context. The account menu links to the existing `/privacy` workflow. Assistant conversation, authentication, and privacy surfaces retain their established workflows for their respective design milestones.

## Chart and state ownership

[UserChartWorkspace](../../frontend/src/components/user/UserChartWorkspace.tsx) retains profile and session state, request cancellation, active snapshot identity, settings, and chart selection. The chart field uses the existing North and South Indian SVGs. The graha controls, textual alternative, and selected-placement presentation use the same fact identifier. The planet image depicts an artist's impression. Rahu and Ketu use the distinct node symbols. The complete responsive placement table sits below the instrument.

Guest exploration uses the existing isolated synthetic profile. The chart route keeps the sign-in link in the header and places the guest notice after the primary pane, so resolving the guest session does not push the chart or the empty-state panel down. The calculated chart, unknown-time Moon view, conditional interpretation, ephemeris status, and settings feedback keep their existing data contracts.

## Timing and other user routes

The Vimshottari display maps API-supplied UTC period boundaries onto proportional tracks. The exact start and exclusive end stay visible in the text, including fractional seconds. A native Mahadasha selector and the original Antardasha disclosures expose every period, including short sections on the tracks. The API responses remain the authority for the active period and earlier profile revisions.

The transit overview places the returned ingress events on a track covering the searched window. The accessible results table carries the event values, and Gregorian and UTC controls keep their original behavior. Notifications use the existing chronological order and explicit read status. The review status styling uses the existing status and decision labels. Retained request handlers own preferences, consent, cancellation, pagination and validation.

## Verification

Use the existing loopback browser fixtures for chart and profile workflows, AD/BS inputs, Dasha, Moon windows, review, transit and notifications. The birthplace entry controls sit above the search area so collapsing search feedback on blur cannot move the control during a click. Load `scripts/env.ps1` before the production build and set each suite's loopback origin to that build. The transit fixture's backend origin must match the built API base URL so its synthetic response intercepts the request. R.5 evidence and screenshots live on D: outside the repository.

The held guest-session comparison used fresh Chromium contexts and the same synthetic refresh at each width. At 768 px the R.4 trace attributed movement to the empty-workspace section moving down 149 CSS px as the guest banner entered above it. In R.5 the banner follows the primary pane, and sign-in remains in the header. The local layout-shift sum fell from 0.07295 to 0.00067 at 768 px, from 0.07326 to 0.00063 at 820 px, and from 0.14231 to 0.04620 at 390 px. These runs measure the held transition in the local fixture. The production-build workspace fetched 262 KiB of encoded JavaScript at guest readiness compared with 218 KiB before R.5. Selecting the Moon fetched the shared 122 KiB atlas. The placement image stays separate from the chart geometry and its computed values.
