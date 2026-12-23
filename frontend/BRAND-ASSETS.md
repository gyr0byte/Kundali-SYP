# Celestial Heritage assets and adoption

[Frontend design specification](DESIGN.md) · Approved R.2 direction · R.3 asset preparation

## Brand assets

| File | Format and size | Intended use |
| --- | --- | --- |
| [English first, light](public/brand/logo-en-light.svg) | SVG, 197 × 64, 8,837 B | Primary lockup on ivory and paper |
| [English first, dark](public/brand/logo-en-dark.svg) | SVG, 197 × 64, 8,837 B | Celestial public and dark workspace headers |
| [Nepali first, light](public/brand/logo-ne-light.svg) | SVG, 145 × 64, 8,932 B | Primary lockup on light Nepali surfaces |
| [Nepali first, dark](public/brand/logo-ne-dark.svg) | SVG, 145 × 64, 8,932 B | Primary lockup on dark Nepali surfaces |
| [Monochrome](public/brand/logo-mono.svg) | SVG, 197 × 64, 8,837 B | One-colour use on light backgrounds |
| [Celestial symbol](public/brand/symbol.svg) | SVG, 48 × 48, 399 B | Standalone mark on light stock and compact controls |
| [Scalable icon](public/brand/icon.svg) | SVG, 48 × 48, 533 B | Dark-backed emblem for scalable icon use |
| [Install icon](public/brand/app-192.png) and [large icon](public/brand/app-512.png) | PNG, 192 and 512 square | Raster exports of the existing dark-backed icon.svg |
| [Maskable icon](public/brand/mask-512.png) | PNG, 512 square | Same artwork inset on the brand background for launcher masks |
| [Browser favicon](src/app/favicon.ico) | ICO, 16/32/48 px, 3,712 B | Next.js App Router favicon |
| [Social image](public/brand/social.jpg) | JPEG, 1200 × 630, 61,437 B | R.4 Open Graph card for the approved public landing |

The symbol is original vector artwork inherited from the approved R.2 mark, with thicker optical strokes for the favicon. The letterforms are outlined from [Baskervville](https://github.com/google/fonts/tree/main/ofl/baskervville) and [Noto Sans Devanagari](https://github.com/google/fonts/tree/main/ofl/notosansdevanagari). HarfBuzz shaped the Devanagari text before conversion with FontTools. The resulting SVGs render without font downloads and carry localized names. The social card uses the approved ringed-world artwork with an outlined bilingual wordmark, editorial copy, and decorative chart geometry. The asset is ready for R.4 metadata adoption.

The repository contains the [Baskervville OFL notice](public/brand/Baskervville-OFL.txt), the existing [Noto Sans Devanagari notice](public/fonts/noto-sans-devanagari-OFL.txt), and notices for the existing [Instrument Sans](public/fonts/instrument-sans-OFL.txt) and [JetBrains Mono](public/fonts/jetbrains-mono-OFL.txt) webfonts. The outlined logo does not distribute the downloaded font files. The prototype’s system display stack uses locally available fonts and Georgia fallback. Brand and vector work are first-party Kundali assets.

## Illustration inventory

| Production asset | Original | Delivery | Surface |
| --- | --- | --- | --- |
| [Ringed world, desktop](public/art/celestial-heritage/ringed-world-1672.webp) | ImageGen PNG, 1672 × 941, 1,940,072 B | WebP, 1672 × 941, 125,972 B | Desktop cinematic hero, one responsive source |
| [Ringed world, compact](public/art/celestial-heritage/ringed-world-850.webp) | Same ImageGen PNG | WebP, 850 × 478, 28,544 B | Compact/mobile hero; reuse the CSS crop |
| [Navagraha atlas](public/art/celestial-heritage/navagraha-atlas.webp) | ImageGen PNG, 1774 × 887, 2,094,523 B | WebP, 1500 × 750, 125,240 B | Seven illustrated bodies share a single contact sheet. The last tile is an optional joint node motif. |
| [Observatory instrument](public/art/celestial-heritage/observatory-instrument.webp) | ImageGen PNG, 1122 × 1402, 2,500,342 B | WebP, 950 × 1187, 174,514 B | Vedic-inspired brass instrument and manuscript still life; load below the fold |
| [Rahu](public/art/celestial-heritage/rahu-node.svg) and [Ketu](public/art/celestial-heritage/ketu-node.svg) | Original traced instrument styling | SVG, 240 × 240, 801 B / 800 B | Distinct symbolic ascending/descending lunar nodes. Use localized text labels. |
| [Meridian](public/art/celestial-heritage/meridian.svg) | Original vector from the refined hero framing | SVG, 540 × 490, 535 B | Optional instrument overlay and the wide login and registration introduction |
| [Atmospheric backgrounds](src/app/celestial-heritage.css) | Approved hero, atlas, chart and evidence colour treatments | Reusable CSS gradients | Atmospheric depth with no texture download |

The source renders are original built-in ImageGen outputs from R.2, created using prompts for a golden ringed world with left-side negative space, a warm Navagraha concept sheet, and a brass instrument beside a folio. The existing WebPs were optimized with Sharp and copied by verified SHA-256 without re-encoding. The two hero variants save about 94% and 99% against the source PNG, and the foreground composition uses the smaller file only on compact screens. CSS supplies atmospheric textures rather than extra raster requests. Use visible artist-impression captions where a viewer could mistake illustration for astronomy. Chart geometry and exact values come from the application fixture or authenticated computation.

### R.5.1 landing artwork

| Source | Desktop derivative | Compact derivative |
| --- | --- | --- |
| User-supplied `new_sage.png`, PNG with alpha, 1416 × 1111, 2,465,560 B | [1056 × 829 WebP](public/art/celestial-heritage/sage-1056.webp), 160,768 B | [600 × 471 WebP](public/art/celestial-heritage/sage-600.webp), 58,450 B |
| User-supplied Google Flow `saturn-original.mp4`, 1920 × 1080 H.264, 24 fps, 7 s, 1,346,572 B | [1328 × 586 VP9 WebM with alpha](public/art/celestial-heritage/saturn-transparent.webm), 614,622 B · [First-frame WebP](public/art/celestial-heritage/saturn-static.webp), 102,312 B | [648 × 286 first-frame WebP](public/art/celestial-heritage/saturn-static-648.webp), 32,454 B |

The sage WebPs preserve the supplied transparent artwork. FFmpeg decoded the Saturn clip into a common crop for the video and posters. The graded RGB key reconstructs soft alpha on the ring edges and corrects edge spill. The muted, looping desktop WebM keeps the original 168 frames and has no audio track. Both supplied originals are archived on D: outside the public bundle. The verified video SHA-256 is `c0eff9ad5fffc16dcebe839048e846c5b9d568c1aff198458248e5fa648eee81` and the sage PNG SHA-256 is `26f4ed30dced52d82bb84cccbd60ab2d568e8be5b4de99e28f01df1fe5d8de78`.

The seven-second source has a slight visual difference between its first and last frames. Chromium verified three consecutive native loop boundaries from 6.958 s to 0 s. Firefox displayed the transparent video. The tested Windows WebKit build displayed the static poster because it did not return a usable video frame.

ImageGen output is handled under the [applicable OpenAI terms](https://openai.com/policies/terms-of-use/), which assign output as between the service and the user subject to applicable law. The generated-art provenance record names the tool and the R.2 prompts. No third-party photographs, marks, historical manuscript scans, or quoted corpus passages are distributed with these assets. An artist-impression label communicates the imagery’s role and is independent of attribution requirements. The wordmark contour sources are covered by the OFL notices above.

## Generated-output storage

The built-in ImageGen tool available in the desktop session exposes prompts, input images and transparency, with no destination field. The installed skill documents its default home-level generated-images path. The [configuration reference](https://developers.openai.com/codex/config-reference) describes Codex home-based configuration, but does not establish a per-call or workspace setting for these desktop outputs. A default home change for another client would need separate testing. R.3 used the existing, authorized D: copies and local conversion. The three original files on C: and their independent archival copies on D: matched SHA-256. This milestone placed no new generated originals on C:. Keep the originals in both locations unless their owner directs cleanup. Future generation requires a destination that can be confirmed before invoking the tool.

## Component and skill review

The exact public registry payloads for Animated Group, Accordion 1, Detent Dial and Gantt Chart were inspected without installation. The maintained foundation uses only the already-installed Motion API, native elements and first-party SVG. This keeps production attribution and dependencies straightforward.

| Candidate | Source license and dependencies | Adoption decision |
| --- | --- | --- |
| Motion Primitives Animated Group | MIT upstream. Registry lists Motion only. [Source registry](https://github.com/ibelick/motion-primitives/blob/main/public/c/animated-group.json) · [Upstream](https://github.com/ibelick/motion-primitives) | Reference for short stagger. Use the project’s visible-first presets. If a future import adds value, retain the exact version’s MIT notice. |
| React Bits Orbit Images | MIT plus Commons Clause. The TypeScript variant imports React; the upstream terms restrict standalone, bundled and ported component redistribution. [Source](https://github.com/DavidHDev/react-bits/blob/main/src/ts-tailwind/Animations/OrbitImages/OrbitImages.tsx) · [License](https://github.com/DavidHDev/react-bits/blob/main/LICENSE.md) | Visual reference only. An AGPL distribution must allow redistribution of the component source. Keep the original hero geometry. |
| Watermelon UI Accordion 1 | Public catalog declares MIT. The item adds the `accordion` shadcn registry dependency and declares no direct npm dependencies. [Catalog](https://ui.watermelon.sh/free/react-components) · [Item](https://registry.watermelon.sh/r/accordion-1.json) | Native details covers FAQ/evidence. Consider the item only for a specific controlled pattern and check the resolved primitive, keyboard behaviour, and notices before copying. |
| Kokonut UI Detent Dial | MIT upstream. Item declares Motion and expects the project class merging utility. [Item](https://kokonutui.com/r/detent-dial.json) · [License](https://github.com/kokonut-labs/kokonutui/blob/main/LICENSE) | Design reference for deliberate selection. Prefer labeled controls for planets and Dasha. A future precision control would need native keyboard and touch equivalence. |
| Bklit UI Gantt Chart | MIT upstream. The item declares Motion and eight registry dependencies for context, axes, patterns, tooltip, legend, utilities and calendar markers. [Item](https://ui.bklit.com/r/gantt-chart.json) · [Upstream](https://github.com/bklit/bklit-ui) | Borrow hierarchy and marker principles. For Vimshottari, retain the exact proportional chart and accessible selector before considering a registry component. Review transitive dependencies and strip project-planning assumptions if adopted later. |

MIT candidates can be considered with their exact copyright and license notices retained. Check every resolved registry dependency and downloaded source revision before importing. Project licensing remains AGPL-3.0. The Motion ecosystem dependency already in the manifest is MIT. [Motion license](https://github.com/motiondivision/motion/blob/main/LICENSE.md)

| Installed local skills | Purpose and tracking decision |
| --- | --- |
| `variant`, `design-taste-frontend` | Compare directions only when requested and refine the selected composition. The installed copies have no package-level license notice. Variant also declares explicit invocation. Keep local. |
| `better-writing`, `landing-page-design` | Interface copy and public story. No package-level license notice found in the installed copies. Keep local. |
| `better-motion`, `emil-design-eng` | Motion and interaction craft. No package-level license notice found in the installed copies. Keep local. |
| `impeccable` | Design critique and refinement. Installed frontmatter declares Apache 2.0. Keep local pending a review of shipped helper binaries, assets and notices. |
| `bklit-ui`, `bklit-ui-design` | Visualization and chart styling. No package-level notice in the installed skills. The upstream library license is a separate question. Keep local. |
| `playwright-cli`, `break-ui`, `web-design-guidelines`, `vercel-react-best-practices` | Verification. Vercel’s installed frontmatter declares MIT. No package-level notice was found in the other installed copies. Keep local. |
| `learn-taste` | Explicit preference recording. It is opt-in and has no package-level notice in the installed copy. Keep local. |

The local skill directories are intentionally excluded from this milestone. A separate Kundali skill would duplicate the canonical design rules. The design specification and role briefs are the project-owned guidance.
