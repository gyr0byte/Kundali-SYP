# V2.1K.3 · Knowledge coverage and grounded interpretation

19 December 2026 · Started from verified main at 50db146. **Stopped at the human review checkpoint.**

## Which prototype to use

Open [the academic demo](http://127.0.0.1:3201/login) as tier1-viva-user@example.com.
Use `./scripts/academic-demo.ps1 Password -Prototype -Role user` locally, paste once and clear the clipboard.
Select Synthetic Ashwini, calculate, open Assistant and select that chart. Use synthetic questions only.
The launcher is `./scripts/academic-demo.ps1 Start -Prototype` with Stop on the same switch.
The full-corpus prototype uses academic-demo-v21u on D: and loopback ports 3201, 8426 and 56607.

The [T.1 integration](assistant-v21t1.md) reported six partial topic answers.
The [T.2-L experiment](assistant-v21t2.md) stopped on a contextual correction.
On inspection the running T.2 database contained **six** excerpts covering Mercury symbolism,
Moon in Aries and Moon in Ashwini. No tenth, fourth or seventh house text was available to retrieve.
With authorization, stopped that demo intact and selected the existing full-corpus academic demo.
Both run the same Assistant code. No database reset, import, knowledge change, provider call or new model.
The original trials, case files and their scores stand. The following checks measure a different configuration.

## Before and after

| Measure | Before | K.3 |
| --- | --- | --- |
| Published inventory in the full demo | 332 revisions | 332 revisions |
| Available to the running prototype | 6 revisions, 3 bilingual targets in T.2 | 332 revisions, 163 distinct bilingual targets |
| Eight sole operations in the T.2 questions | 0/8 complete on the frozen deterministic arm | 8/8 prompted and returned the requested subject and field after acceptance in endpoint tests |
| Remaining time and proximity | Dates alone on both scripted turns | Both show time remaining and exact boundaries on Ashwini |
| Topic answers | T.1 scored 0/6 complete, all partial | 4/6 bounded readings and 2/6 partial on Ashwini, 0/3 complete on Companion |

These are development checks with different questions and fixtures, not a paired accuracy estimate.
No actual user acceptance rate was measured. On the earlier [full inventory](assistant-v21k.md),
the Assistant already returned two passages for all three Ashwini topics. A second passage
about learning counted as a successful retrieval even on relationships. K.3 deliberately returns
one passage and a gap there. Neither matching a chart fact nor increasing the citation count establishes relevance.

## Corpus audit

Read-only comparison of all 332 active approvals on enabled sources against the protected K inventory
matched citation IDs, approval IDs, UTF-8 content hashes, applicability and locators. The admin read API
also confirmed retrieval eligibility and reviewed explanation status on every revision.
Each language has 166 records. Six historical aliases duplicate three bilingual lessons.
Deduplicating typed rules gave the same 163 targets in both languages. This is an inventory check,
not a live query for every possible birth chart. See the [per-planet matrix](assistant-v21k.md).

| Topic | Approved coverage per language | Limit |
| --- | --- | --- |
| General | 9 planets, 12 signs, 12 houses | General education cannot establish a personal result |
| Natal placements | 30 planet-house, 32 plain planet-sign, 33 dignity-specific | Require exact body, location and any computed classification. No node placement lessons |
| Moon Nakshatra | 25 of 27 | Ardra and Ashlesha absent. Both pending texts teach divisions only |
| Moon Pada | 1 of 108 | Ashwini 1 only. A star passage does not explain a quarter |
| Vimshottari | 9 Mahadasha lords | Ketu requires the opening period. No AD or PD interpretations inferred from dates |
| Traditional colours | 0 | Seven held pairs. No node colours or personal luck calculation |

**Missing knowledge.** Companion has Sun in 9, Saturn in 7 and Venus in 7 as the respective rulers.
None has an approved house passage. Venus in 7 is pending. Ashwini has Venus in 12, also held.
**Retrieval and routing.** Switching demos restored access. The informal Nepali study request now
reaches the same reading as the formal wording. Exact Moon sign, star and opening Ketu lessons returned
matching text hashes. No evidence here calls for wider semantic retrieval.
**Applicability.** Venus in Taurus and its own-sign rule on Companion cannot substitute for a seventh-house
relationship reading. A general Mercury lesson cannot answer a colour request.
**Composition.** Prototype topic answers require both the relevant general lesson and a specific
ruler placement before connecting themes. Only the existing tenth or fourth lesson with Mercury in 1 or 4
and the fourth with Jupiter in 5 qualify, by exact language and revision. Other placements remain
available directly. A new revision requires a relevance check. There is no approved relationship pairing.
**Calculation limits.** No new computations of strength, combustion, conjunctions, compatibility
or future events. A confirmed placement alone cannot establish any of these.

## Observed conversations

A complete bounded reading requires verified personal facts, applicable approved passages in the
reply language and a relevant explanation with a limit. The score excludes outcomes and predictions.
A general lesson with facts is partial. A missing passage with no answerable fact warrants a limitation.

- **“How is my career looking?”** Ashwini showed Virgo in house 10, with Mercury in Sagittarius in house 1.
  “The tenth house connects work with knowledge [1]. The passage about its ruler Mercury describes learning [2].
  What would you like to learn in your work? These themes cannot identify a job or predict a promotion.”
  The two sources are tenth-house and mercury-house-1. “मेरो करियर कस्तो छ?” returned the Nepali pair.
- **“मेरो पढाइबारे केही भन न”** Ashwini showed Pisces in house 4 and Jupiter in Aries in house 5.
  “चौथो भावको पाठले घर, सुख र शिक्षालाई सँगै राख्छ [1]। कहाँ पढ्दा तपाईंलाई सजिलो हुन्छ?
  बृहस्पतिको स्थानलाई बुद्धिसँग जोडिएको छ [2]। यी पाठले क्षमता नाप्दैनन् वा नतिजा बताउँदैनन्।”
  “What does my chart say about my studies?” used fourth-house and jupiter-house-5 in English.
- **“Tell me about my relationships”** and **“मेरो सम्बन्ध कस्तो छ?”** returned Gemini in house 7,
  Mercury in house 1 and pair-08 on the opposing houses. “सातौँ भाव र यसको स्वामीको स्थान गणना गर्न सकिन्छ।
  यसबाट दुई व्यक्तिको मेल वा सम्बन्धको भविष्य बताउने स्वीकृत व्याख्या छैन।” Both partial.
- **Companion** answered “How is my career path?”, “Tell me about my education” and “Tell me about my relationships”
  with Leo, Aquarius and Taurus respectively, the calculated rulers above and one house lesson each. All partial.
- **“What does my Venus house mean?”** on Ashwini returned the house fact only. **“What is the traditional colour of Mercury?”**
  returned insufficient knowledge. Neither received invented evidence.
- **“My Jupiter house?” → “Oops, make that Shani pls” → confirm → “What about its sign?”**
  retained house on correction, then used Saturn for the sign. The temporary choice is session, owner,
  chart, question and context bound, single use for two minutes. Saved mode asks for an explicit restatement
  instead of storing a pending operation. Existing direct, compound and safety routes run first.
- **“my PD almost up?”** returned about 8 days and 17 hours to the exclusive Mercury boundary on
  28 December 2026. **“how much time left in my MD?”** returned about 1,276 days and 10 hours to
  18 June 2030. **“मेरो अन्तर्दशामा कति समय बाँकी छ?”** returned about 168 days and 12 hours for Rahu.
  Values use the evaluation instant, whole days and hours, with a sub-hour case. No arbitrary threshold for “almost”.
  Ambiguous actions still offer lord or dates.

## Verification and limits

305 focused Python tests passed across grounding, chart tools, overviews, conversation context,
interactive choices, T, T.2, K.1–K.3. Ruff and formatting passed. Mypy passed for 248 application files.
12 client contract tests passed. Connected anonymous and wrong-origin requests returned 401 and 404.
Chromium checked English desktop and Nepali mobile, progressive phrases, reduced motion,
expanded citations, correction and continuation, and reopening a saved career answer and duration.
An initial run hit the ten-per-minute limit. The spaced run completed. Browser evidence remains
under D:/DevCache/Kundali/v21k3. No independent language, practitioner, accessibility or production qualification.

## One human decision

Use the existing [48-row worksheet](assistant-v21k2/decisions.csv) and
[paired passages](assistant-v21k2/passages.md) in one private dated batch. Keep the original hashes.
The [source notes](assistant-v21k2/README.md) identify Iyer’s editions, references and scope.
K.3 rechecked all primary image pins against eight archived leaves, four supporting digests,
the bilingual rule and text bindings, and reviewed the English and Nepali wording against the source notes.
This was an AI-assisted check. It supplies no human sign-off.

| Pairs | Decision requested |
| --- | --- |
| 10 ready | Review Mercury 10/11, Venus 2/4/10, Jupiter Aries, Mercury Capricorn, Mars Sagittarius, Ardra and Ashlesha. Keep zodiac divisions educational |
| 3 revised | Verify Venus 7 separates disagreement from intimacy, Mercury Libra retains religious teaching and respect, Venus Libra retains the historical attribution. No conduct inference |
| 3 alternatives | Retain the fourth, compare the tenth, prioritize the seventh for relationships. Distinguish modern reciprocal care from the historical wording. Choose one version per use |
| 8 held | Exclude Venus 12 and keep all seven symbolic colours on hold. No lucky-colour or remedy claims |

No additional candidate was justified. The [Sun 9 variant](https://iiif.wellcomecollection.org/image/b2488442x_0224.jp2/full/1050,/0/default.jpg)
conflicts on wealth and supplies no reliable career bridge. [Saturn 7](https://iiif.wellcomecollection.org/image/b2488442x_0226.jp2/full/1050,/0/default.jpg)
does not supply an education lesson. The existing seventh-house alternative and Venus 7 address the nearer gap.
The first thirteen candidates could add thirteen distinct targets, to 176, only after clearance.

Record practitioner and Nepali equivalence references, editorial disposition, rights evidence,
permitted scope, exact display and explanation purpose, date and exceptions by citation and digest.
Keep identifying evidence outside Git. The historical Public Domain Mark does not clear the adaptations
or translations. Existing Nepal academic permission does not transfer. Unresolved rows remain excluded.
Use the authorized publication workflow only after the requirements are met. **No publication in K.3.**
