# Kundali frontend design specification

**Celestial Heritage** is Kundali’s approved visual direction. The [project plan](../docs/Kundali_Project_Plan.md) and [product brief](../PRODUCT.md) govern product scope. This file governs visual implementation, including surface briefs. R.3 establishes the assets, opt-in tokens and motion presets. Production surface adoption starts with the public landing in R.4.

Kundali computes Vedic chart facts deterministically, then offers culturally grounded traditional interpretation with inspectable evidence. Every chart and reading must carry a visible note that astronomical positions are computed and traditional meanings are for reflection and cultural exploration. Traditional meanings have not been scientifically established as predictions.

## 1. Brand identity

Write **Kundali** in English and **कुण्डली** in Nepali. The celestial symbol combines an instrument ring, a North Indian chart diamond, a tilted orbit, and a central point. The mark is decorative geometry. The interactive landing chart below the hero uses accurate North Indian geometry from the synthetic fixture.

Use a bilingual lockup with the interface language first. Choose the light, dark, or monochrome artwork from the [asset inventory](BRAND-ASSETS.md). Use the standalone mark in square spaces and the tuned favicon at 16–48 px. Aim for a bilingual lockup at least 146 CSS px wide, scaled proportionally, with clear space at least one-eighth of the symbol’s width. Switch to the standalone mark and a localized accessible name below that size. Keep the alternate script legible. When both logos appear near text that already identifies the site, provide one accessible name for the link. Place marks on stable-colour surfaces with adequate contrast.

Editorial direction comes from the refined R.2 preview. An atmospheric ringed world is secondary to a brass-framed chart and readable editorial copy. Warm ivory provides a release after the opener, burgundy frames the Navagraha gallery and evidence, and sandstone supports methods and time. Product evidence stays in the foreground.

## 2. Design tokens and typography

Use [Celestial Heritage CSS](src/app/celestial-heritage.css) for new surfaces. Set `data-heritage-surface="light"` or `"dark"` at a surface boundary, and consume its semantic roles. Set the actual text and background properties where the design calls for them. Existing surfaces continue to use their established tokens until migrated. Use the approved mode rather than coupling it to the browser’s colour-scheme preference.

| Primitive | Value | Role |
| --- | --- | --- |
| Celestial | `#0b0c11` | Public stage and dark canvas |
| Midnight | `#111219` | Quiet chart backdrop |
| Night sheet | `#17151d` | Raised dark content planes |
| Ivory and paper | `#f8f3e9`, `#fff9f0` | Editorial ground and light sheets |
| Sandstone | `#e9d6bb` | Procedure and timeline backdrop |
| Burgundy | `#502625` | Cultural and evidence feature sections |
| Terracotta | `#873d2d` | Light-surface action and annotation |
| Brass and gold | `#c09456`, `#edbd7e` | Instrument details and dark-surface action |
| Espresso | `#2b1e1a` | Primary ink on light paper |

| Semantic role | Light | Dark |
| --- | --- | --- |
| Primary and muted text | `#2b1e1a` / `#625047` | `#f6ead9` / `#d2baa3` |
| Decorative rule / control boundary | `#c5a995` / `#896852` | `#695449` / `#ac8969` |
| Action / action text | `#873d2d` / `#fff4e5` | `#edbd7e` / `#251913` |
| Focus | `#a34a32` | `#ffd6a1` |
| Selected foreground / fill | `#682e23` / `#eed9ba` | `#fff0da` / `#71392c` |
| Success foreground / fill | `#226346` / `#e7f2e6` | `#acf0cc` / `#182d25` |
| Warning foreground / fill | `#82400f` / `#fff0d9` | `#ffd49a` / `#382718` |
| Error foreground / fill | `#9e2927` / `#fae5e2` | `#ffc0b6` / `#3c2023` |
| Neutral foreground / fill | `#66514a` / `#efe2d0` | `#dbccbd` / `#2c262c` |
| Disabled foreground / fill | `#6d5b51` / `#eadcca` | `#b7a495` / `#302831` |

Use semantic tokens with a text label for success, uncertainty, unknown and destructive states. Exact and verified states may use success where meaningful. Fallback or mixed ephemeris, Lagna sensitivity, conditional results and approximate time may use warning. Preserve the existing meaning of retrograde. Use the control line for meaningful boundaries, the decorative line for separators. Bright instrument ticks and art do not convey the selected state by themselves. Controls and selection need a readable label, foreground, and distinguishable state even without colour.

**English** display uses the approved Baskerville Old Face system face where present, followed by Georgia. This stack ships system fallbacks and no system font binaries. Confirm line breaks under both in R.4. Use bundled Instrument Sans for ordinary interface text and JetBrains Mono for scientific values, timestamps and fact IDs. Use `tabular-nums` on quantities. Body text starts at 1 rem with approximately 1.55–1.65 line-height. Use editorial display for the public page hierarchy and occasional meaningful workspace headings. Keep repeated workflow labels at body scale.

**Nepali** uses the bundled Noto Sans Devanagari for body, interface and display. Give Devanagari headings normal tracking, a taller line box and its own responsive font scale. Allocate roughly 25–35% room for longer strings. Avoid clipped matras, synthetic italics and forced capitalization. Keep Devanagari fallback in body and data stacks. Maintain `next-intl` parity between English and Nepali dictionaries, keep classical terms recognizable with explanations, and mark the document language and any embedded citation in its own language. Preserve the local font and its SIL OFL notice.

## 3. Composition and imagery

Use spacing steps of 4, 8, 12, 16, 24, 32, 48, 72 and 96 px, with a maximum content width of 1230 px and fluid gutters. Sections align to consistent edges, with full-width atmospheric fields where appropriate. Keep native page flow. At desktop, set editorial copy and its focal image side by side. At mobile, give copy and actions a dedicated row above the illustration. Protect the legibility of Devanagari copy and set image dimensions or reserved aspect ratios to keep art from shifting text.

Use 3–4 px radii on compact data and controls, 16 px for occasional public feature panels, and pill shapes for prominent landing actions and a few selectors. Keep data surfaces calm and largely flat. Use rules to create alignment and grouping. Reserve elevation tokens for overlays, menus and dialogs. An atmospheric layer may place planet texture, soft tonal depth, or fine brass tracery behind the chart. Fade decorative detail out under text, focus indicators and chart labels. Use the public atmosphere, atlas, chart and evidence gradient tokens selectively. Maintain surface and text contrast through the entire gradient.

Use simple line icons at a consistent weight. Atlas illustrations share directional warm light, photographic textures, and a near-black surround. The public hero uses transparent artwork on ivory. Rahu and Ketu use symbolic ascending and descending lunar nodes. Editorial astronomical instrument artwork may evoke Vedic heritage. Caption generated art as an artist’s impression. Decorative sky art, geometric traces and node symbols must stay distinguishable from plotted or calculated chart data. Preserve artwork provenance and licensing notices from the asset inventory. Serve one responsive source per hero layer, lazy-load below-fold illustrations, and choose images and geometry based on transfer, decoding and paint costs.

## 4. Surface rules and product boundaries

### Public landing

Set the public hero on warm ivory with burgundy editorial type and the bilingual light-surface brand. Place the supplied sage in front of the ringed planet, with the copy and both actions on their own ground. Stack copy and actions before the artwork at compact widths. Keep registration, sign-in and sample exploration on their verified entry paths. Follow the birth sky, Navagraha, interactive chart and calculation steps with the seven chart views, Kundali Milan, monthly Panchang, Dasha and transits. After the Assistant, show the supervised directory, demo plans and bilingual reports on mobile before tradition, practitioner review, privacy, FAQ and the closing actions. Keep sample content explicitly synthetic and isolated from saved profiles. Avoid fabricated claims, social proof, practitioner endorsements, or implied support for features marked pending. Explain local, validated serving behavior clearly and distinguish chart facts, approved passages and uncertainty. Select one responsive source per illustration layer. The chart and proof remain readable and interactive when the decorative images or animation are absent.

The V2 tour alternates dark chart and membership sections with light editorial spreads. Use the approved synthetic README WebPs in public/previews at their original aspect ratios with localized alternatives and full-size links. Keep essential details in selectable text. The plan rows describe the default illustrative catalogue only. Keep checkout and account decisions out of this route.

### User workspace

Default to chart first, with profile, time certainty, conventions and ephemeris provenance within reach. Display North and South Indian chart geometry without refashioning computed facts as decorations. Keep the SVG, planet table and cited fact selection synchronized. Provide a readable table and selection controls as alternatives. Use a proportional Vimshottari timeline with explicit period boundaries and a legible fallback selector. Keep timings and chart calculations linked to the correct snapshot. Distinguish astronomical transit events from decorative or traditional views. Keep Grounded Chat, transits, alert controls and the privacy route accessible through the established navigation.

Preserve encrypted birth profiles, explicit location and IANA time zone, AD/BS source calendar separate from the display calendar, and the exact, approximate and unknown calculation modes. Avoid silent Kathmandu prefill. Preserve staged settings, Whole Sign as the fixed convention, and the scope of Dasha year-length changes. Distinguish Swiss Ephemeris, Moshier, mixed and unknown provenance. Only expose derived facts for allowable interpretation. Keep exact source excerpts, fact IDs, chunk IDs and confidence states intact. Keep the synthetic North London fixture isolated. Show unsupported, uncertain and pending conditions with their existing contracts.

### Practitioner and administration

Use the bilingual dark-surface wordmark, a visible role label and a warm ivory working area for the astrologer and administrator panels. Mark the active section with a colored rule and explicit current state. Use terracotta for the practitioner accent and antique brass for administration. Put work first with aligned registry rows, direct filters and explicit status labels. Keep decisions tied to the selected review with its reference and keyboard links at narrow widths.

Give the submitted claim a distinct heading. Present computed facts and conventions as structured evidence. Set approved quotations apart from the submitted reading and retain their exact text, declared language and source references. Keep eligibility and reviewer approvals, role gates and the one-request startup queue contract. Preserve categorized approve/edit/reject and withdrawal behavior. Birth date, time, location and user identity stay outside the derived review view. Label pending capabilities accurately, including Tier 1 authoring where pending. [Operational workspaces](../docs/architecture/celestial-heritage-operational-workspaces.md)

Preserve administrator activation and deactivation safeguards, suspensions, approvals, and sanitized audit inspection. Keep operational totals and pending analytics distinct.

### Authentication and privacy

Use the light bilingual wordmarks and a warm ivory masthead. On wide screens the authentication form shares one sheet with its heading and a lightweight meridian illustration. Stack the heading above the fields at compact widths. Label the email identifier and password explicitly. Keep the browser autocomplete roles for username, current password and new password, and put the registration length guidance next to its field.

Separate the account summary, owner JSON export, storage and retention information, and permanent deletion. Use the explicit destructive action label with its warning treatment. Preserve the native dialog, current-password check, cancel focus, uncertain outcome and confirmed receipt. Retain the distinction between live erasure and the separate rules governing audit traces, backups and external copies. [Revamp acceptance](../docs/architecture/celestial-heritage-acceptance.md)

Authentication, authorization, same-origin BFF refresh cookies, CSRF/Origin checks, in-memory sessions and rotation, API allowlists, citation bindings, review consent and calculator contracts remain engineering boundaries. Keep endpoint behavior and the approved corpus intact.

## 5. Motion

Use the installed Motion for React 15.0.1 for scripted motion, with [the shared presets](src/lib/design/heritage-motion.ts) and [the scoped provider](src/components/design/HeritageMotionProvider.tsx). Use CSS for immediate hover, state borders, and one-shot atmospheric layers. Load lightweight features by default. Opt in to layout features only for an interaction that uses `layout` or `layoutId`. Keep animation islands narrow so an editorial entrance does not affect navigation, static copy, or an unrelated operational workspace.

Inside the provider, use the named lightweight element exports from `motion/react-m`, such as `button as MotionButton`. Spread the result of `useHeritageMotion` into the element and keep the semantic state on the native control.

| Interaction | Preset and treatment |
| --- | --- |
| Cinematic entrance | `cinematic`, 600 ms ease-out, 10 px settling motion, first paint readable. If staggering copy, step around 45–55 ms and keep the actions present. |
| Section entrance | `section`, 380 ms for a one-time 6 px settle. Use selectively on the landing page. |
| Expandable details | `disclosure`, 220 ms for up to 4 px. Keep native semantics and restore focus where a controlled disclosure removes content. |
| Shared layout | `sharedLayout`, 260 ms position only where a transition explains continuity. Preserve the underlying selection and use the scoped layout-feature provider. |
| Planetary selection | `planetarySelection`, 260 ms settling on decorative artwork. Swap the value and selected label immediately. |
| Chart highlight | `chartHighlight`, 170 ms for decorative stroke or fill feedback. Keep the selected cell, row and keyboard state synchronized. |
| Navigation indicator | `navigationIndicator`, 170 ms with a stable label and selected mark. |
| Button feedback | `buttonFeedback`, 140 ms from 0.98 scale with no bounce. Focus feedback stays immediate. |
| Timeline | `timeline`, 260 ms with a 4 px settle when switching layers, retaining accurate period width and dates. |
| Evidence | `evidenceDisclosure`, 220 ms with a 4 px settle. Show citation text and focus targets immediately. |

Use transform and opacity for moving interface layers. Do not animate layout height across workspaces when it interrupts a recurring task. In the R.5.1 hero, the sage enters as one layer and the supplied Saturn video provides the motion inside a fixed frame. Use a labeled Pause or Play icon for the looping desktop video. Suspend it out of view or in a hidden tab, and resume it when visible unless the visitor paused it. Under reduced motion and at compact widths, show the matching static frame. Never let animation delay navigation, hide content during hydration, interrupt keyboard focus or communicate the only state change.

## 6. Accessibility and verification

- Follow WCAG 2.1 AA. Target at least 4.5:1 for ordinary text and placeholders, 3:1 for large text and essential control boundaries, and a visible two-pixel keyboard focus ring. Check contrast over artwork, gradients, status surfaces and in both modes.
- Use landmarks, correctly ordered headings, and a keyboard skip link to programmatically focusable content. Keep explicit button and link semantics. Confirm Enter and Space where appropriate, Escape and focus restoration for overlays, and focus containment for dialogs. Keep focus clear of sticky bars and aim for 44 px touch controls.
- Give form controls an explicit label, ID, name, and the appropriate type, input mode and autocomplete. Announce validation errors and changes to live status.
- Provide a synchronized text or table equivalent for charts, with native buttons on the desktop table and stacked mobile view. Give interactive cells an accessible name that includes the visible abbreviation and the corresponding house or sign. Expose the pressed state programmatically. Make inactive presentations unreachable so keyboard users do not encounter duplicate actions.
- Check 1440/1280 desktop, 820/768 tablet, and 390/320 mobile widths and test both languages. Use actual content including mixed scripts, long evidence, placeholder states and reflow at 200% zoom. Test local font loading, reduced motion, contrast, stable image dimensions, and no unexpected browser errors or network requests.
- Keep real browser checks proportionate to the change. Load [the D: environment](../scripts/env.ps1) before running the existing local tooling. Run lint, TypeScript, and the production build. Use Playwright’s installed API for visual and interaction evidence. Run the acceptance smoke of the relevant user flows for R.4 and later adoption.

Preserve the App Router, strict TypeScript, Cache Components and Partial Prefetching. Follow the [frontend agent instructions](AGENTS.md) for installed Next.js documentation and the [existing browser suite](e2e/auth-browser.test.mjs) for auth coverage. The same-origin auth BFF uses an HttpOnly refresh cookie, Origin validation and the `X-Kundali-CSRF` header. Keep the in-memory provider’s lock and broadcast behavior, the API client’s omitted credentials and single 401 retry, and the synthetic-data assertion on live paths.

## 7. Skill and component orchestration

Use this file as the single visual authority. The [component and skill review](BRAND-ASSETS.md#component-and-skill-review) records the local skill inventory, license decisions and component candidates. Creative direction uses Variant and Design Taste within the approved scope. Better Writing covers interface copy and Landing Page Design supports public storytelling. Better Motion and Emil Design Engineering guide motion. Impeccable refines hierarchy, Bklit guides data visualization, and Playwright, Break UI, Web Design Guidelines and Vercel React Best Practices support verification. Learn Taste records a preference only after explicit approval. Keep third-party skill installations local unless their license, provenance and executable contents have been reviewed for redistribution.
