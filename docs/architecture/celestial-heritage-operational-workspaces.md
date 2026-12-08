# Celestial Heritage operational workspaces

R.7 applies the [Celestial Heritage design](../../frontend/DESIGN.md) to `/astrologer` and `/admin`. The routes share the approved bilingual wordmark, compact language and account controls, ivory work area, and active-section treatment. Terracotta marks practitioner navigation and antique brass marks administration. The role routes load their own scoped styles and reuse the existing vector logos.

## Practitioner review

The queue puts the submitted time and full review reference together and uses status labels for assignment and outcomes. Filters, refresh and pagination use the existing server query and counts. The current item remains identifiable between evidence and decision at narrow widths. The shared inspector presents the submitted claim, computed and conditional evidence, approved quotations, source provenance, calculation conventions and recorded decisions in distinct treatments. Passage language remains on the quotation and its approved text is rendered verbatim.

The workspace retains ownership of the standing check and initial queue page. The review panel owns selection, stale-request protection, consent and assignment checks, and decisions. Administration shares the evidence presentation and keeps its separate oversight and release capabilities. The role, request and privacy boundaries are those in [practitioner and administrator acceptance](practitioner-admin-public-19.3.md), [astrologer review](astrologer-review.md) and [account privacy](privacy.md).

## Administration and the editorial library

The overview uses counts returned by the existing administrative endpoints. Account and practitioner registries retain record-specific confirmation and result focus. The audit registry shows the returned time, action, actor and target, with redacted values kept redacted. The library groups source identity, edition, language and version with rights, clearance, readiness and serving state.

The searchable list preview, verbatim source, editorial assessment and exact-text display approval each have distinct headings. The existing controls retain applicability and rights checks, exact citation and digest binding, and separate import, publish and withdrawal operations. The [knowledge ingestion contract](knowledge-ingestion.md) owns these rules and the runtime and editorial connection boundaries.

## Motion and verification

Native controls provide immediate active, hover and focus feedback. Motion uses the existing reduced-motion-aware evidence disclosure preset for the shared inspector and passage detail. A short CSS entrance applies to native dialogs when permitted by the motion preference. The routes use project-owned components and existing dependencies. Design references included operational table hierarchy, compact header controls and disclosure timing. [Watermelon UI](https://ui.watermelon.sh/) · [Kokonut UI](https://kokonutui.com/docs) · [Motion Primitives](https://github.com/ibelick/motion-primitives) · [Bklit UI](https://bklit.com/)

Run the astrologer, administrator, knowledge and review browser suites against the loopback production build. The fixtures intercept every relevant session and API call. Chromium covers populated English and Nepali screens through 320 CSS pixels and a native 200% zoom decision workflow. The focused `operational workspace smoke` cases passed in Firefox and WebKit with no targeted axe findings. The broader cross-engine suite separately reports label/content accessible-name mismatches on the existing user chart controls. These checks cover the frontend contracts with synthetic data. Independent operator usability, screen-reader use, Safari and physical-device checks remain open. Local captures, the recording and run logs live on D: outside Git.

At fixture readiness, Chromium made one authorized practitioner queue GET with the existing submitted filter, limit 20 and offset 0. Reactivating the selected filter issued no extra request. Advancing and returning a page used offsets 20 and 0. The practitioner startup transferred 245,693 bytes of JavaScript across 13 resources, with 241,793 bytes of encoded bodies. The administrator startup transferred 268,931 bytes across 13 resources, with 265,031 bytes of encoded bodies. These are loopback Resource Timing samples from fresh browser contexts.
