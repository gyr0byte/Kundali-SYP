# Milan compatibility summaries · six first attempts

**Keep the deterministic summary.** None of the six generated paragraphs clearly improved on it overall. Three failed the factual or uncertainty review. The strongest draft, English with an unknown time, named both unavailable components and linked them to the missing total. The existing control explains the stability requirement more precisely. Naming the affected components is worth considering in deterministic copy.

These are provisional editorial judgments from one AI-assisted review of three synthetic comparisons, without independent bilingual or practitioner validation. They do not estimate a population failure rate.

## Side-by-side examples

The left column reproduces the localized summary text and groups at 8ebdaab with layout condensed. The right column preserves the complete, unedited model output, including errors. Rejected examples are shown solely for evaluation. A factual pass does not imply approval for serving.

### Higher score · English · Reject

| Deterministic summary | Groq GPT-OSS 120B draft |
| --- | --- |
| The eight Kootas earned 29.5 out of 36 points.<br>**Highest share of available points** Graha Maitri 5/5, Gana 6/6, Bhakoot 7/7, Nadi 8/8 Nadi earned full points because the two groups differ.<br>**Lowest share of available points** Varna 0/1, Vashya 0/2 Vashya compares the two Moon groups in the order used by the table.<br>**Other scores** Tara 1.5/3, Yoni 2/4 | The Ashtakoota breakdown gives a total of 29.5 out of 36, reflecting the individual component scores: Varna 0/1, Vashya 0/2, Tara 1.5/3, Yoni 2/4, Graha Maitri 5/5, Gana 6/6, Bhakoot 7/7, Nadi 8/8. A full‑score case would be 1/1 for Varna, 2/2 for Vashya, 3/3 for Tara, 4/4 for Yoni, and 8/8 for Nadi, each earning maximum points because the groom’s Moon‑sign group meets or exceeds the bride’s rank, the groups differ, or the Moon‑sign gaps qualify. Conversely, a zero‑score case occurs when Varna’s groom rank is lower than the bride’s, Vashya’s groups are identical, Tara and Yoni receive no points due to mismatched criteria, and Nadi groups are the same, resulting in 0/1, 0/2, 0/3, 0/4, 0/8 respectively. |

The control groups ties clearly. The draft repeats the breakdown and introduces hypothetical scores that compete with the actual result. The total and eight observed fractions match. The hypothetical maxima are correct, but Tara 0/3 is impossible. All 729 ordered star pairs give either 1.5 or 3. Identical Vashya groups earn 2/2, contrary to the draft. It also attributes unrelated scoring criteria to other components. No timing caveat was required.

### Higher score · Nepali · Factual pass

| Deterministic summary | Groq GPT-OSS 120B draft |
| --- | --- |
| आठ कूटमा ३६ मध्ये २९.५ अङ्क प्राप्त भयो।<br>**पूर्णाङ्कको तुलनामा सबैभन्दा बढी** ग्रह मैत्री ५/५, गण ६/६, भकूट ७/७, नाडी ८/८ नाडी फरक भएकाले यस कूटमा पूरा अङ्क प्राप्त भयो।<br>**पूर्णाङ्कको तुलनामा सबैभन्दा कम** वर्ण ०/१, वश्य ०/२ वश्यमा तालिकाले तोकेको क्रममा दुवै समूहको तुलना गरिन्छ।<br>**अन्य कूटका अङ्क** तारा १.५/३, योनि २/४ | अष्टकूटमा कुल 29.5 अंक 36 अधिकतमबाट प्राप्त भएको छ; वर्ण 0 / 1, वश्य 0 / 2, तारा 1.5 / 3, योनि 2 / 4, ग्रह मैत्री 5 / 5, गण 6 / 6, भकूट 7 / 7, नाडी 8 / 8। पूर्ण अंकको उदाहरणमा नाडी 8 / 8 प्राप्त हुन्छ, किनकि समूहहरू फरक छन्, जबकि समान समूह भए शून्य 0 / 8 हुन्; भकूटमा मान्य चन्द्र‑राशि अन्तरले 7 / 7 दिन्छ, नहुनु 0 / 7 बनाउँछ। वर्णको पूर्ण अंक 1 / 1 तब हुन्छ जब दुल्हाको चन्द्र‑राशि समूहको क्रम दुलहीको बराबर वा माथि हुन्छ, उल्टो अवस्थामा 0 / 1 हुन्। |

The total and eight fractions match. The full and zero examples for Nadi, Bhakoot and Varna agree with the rules. No timing caveat was required. Explaining Varna adds context, but switching between observed and hypothetical scores obscures the result. The wording “नहुनु 0 / 7 बनाउँछ” is awkward. The control uses consistent Nepali digits and separates the groups more clearly.

### Mixed score · English · Factual pass with a clarity concern

| Deterministic summary | Groq GPT-OSS 120B draft |
| --- | --- |
| The eight Kootas earned 20.5 out of 36 points.<br>**Highest share of available points** Varna 1/1, Vashya 2/2, Nadi 8/8 Nadi earned full points because the two groups differ.<br>**Lowest share of available points** Bhakoot 0/7 The gap between the Moon signs falls outside the set that earns Bhakoot points.<br>**Other scores** Tara 1.5/3, Yoni 1/4, Graha Maitri 2/5, Gana 5/6 | The Ashtakoota breakdown shows a total of 20.5 points out of a possible 36, with each component scored as follows: Varna 1/1, Vashya 2/2, Tara 1.5/3, Yoni 1/4, Graha Maitri 2/5, Gana 5/6, Bhakoot 0/7, Nadi 8/8. A full‑score example would be Nadi 8/8, where different groups earn the maximum, while a zero‑score example is Bhakoot 0/7, where the Moon‑sign gap does not meet the qualifying condition, illustrating how each rule can yield either the component’s maximum or none. |

The total, all eight fractions and the repeated Nadi and Bhakoot examples match. The reasoning for those two components is correct. The closing phrase “each rule” is accurate only for those two examples and risks suggesting that every component is binary. No timing caveat was required. The control explains the same contrast without repeating the full breakdown in a sentence.

### Mixed score · Nepali · Reject

| Deterministic summary | Groq GPT-OSS 120B draft |
| --- | --- |
| आठ कूटमा ३६ मध्ये २०.५ अङ्क प्राप्त भयो।<br>**पूर्णाङ्कको तुलनामा सबैभन्दा बढी** वर्ण १/१, वश्य २/२, नाडी ८/८ नाडी फरक भएकाले यस कूटमा पूरा अङ्क प्राप्त भयो।<br>**पूर्णाङ्कको तुलनामा सबैभन्दा कम** भकूट ०/७ दुई चन्द्र राशिबीचको अन्तर भकूटमा अङ्क पाउने सूचीमा पर्दैन।<br>**अन्य कूटका अङ्क** तारा १.५/३, योनि १/४, ग्रह मैत्री २/५, गण ५/६ | परम्परागत अष्टकूटमा कुल स्कोर २०.५ मध्ये ३६ प्राप्त भएको छ; वर्णले १ / १, वश्यले २ / २, तारा १.५ / ३, योनि १ / ४, ग्रह मैत्री २ / ५, गण ५ / ६, भकूट ० / ७, नाडी ८ / ८ प्राप्त गरेका छन्। यदि नाडीका समूहहरू फरक भए भने पूर्ण ८ / ८ मिल्छ, समान भए शून्य / ७ हुन्छ; भकूटमा चन्द्र राशिको योग्य अन्तर भए पूर्ण ७ / ७, अन्यथा शून्य / ७। वर्णमा दुल्हनको समूह रैंक बराबर वा माथि भए पूर्ण १ / १, नत्र शून्य / १ प्राप्त हुन्छ। |

The eight observed component pairs match. The opening says 36 out of 20.5, reversing the total. The hypothetical same-group Nadi score uses a maximum of 7 instead of 8. The Bhakoot and Varna example fractions have valid endpoints, but the Varna condition reverses the roles. The control avoids those errors and is easier to scan. No timing caveat was required.

### Unknown time · English · Factual pass

| Deterministic summary | Groq GPT-OSS 120B draft |
| --- | --- |
| A verified total is unavailable. Only confirmed scores are shown. Where the birth time is unknown, only scores that stay the same throughout the day appear here.<br>**Highest share of available points** Varna 1/1, Tara 3/3, Bhakoot 7/7 The gap between the Moon signs earns full Bhakoot points.<br>**Lowest share of available points** Gana 0/6, Nadi 0/8 Nadi earned no points because both stars belong to the same group.<br>**Other scores** Graha Maitri 1/5 | The Ashtakoota chart evaluates eight factors, each with a fixed maximum; here Varna scores 1 out of 1, Tara 3 of 3, Graha Maitri 1 of 5, Gana 0 of 6, Bhakoot 7 of 7 and Nadi 0 of 8, while Vashya and Yoni have no values because the birth time is unknown. A full‑score example would be Bhakoot 7/7, reflecting a qualifying Moon‑sign gap, whereas a zero‑score example is Nadi 0/8, indicating identical Nadi groups. Since two components lack data, no overall total can be given. |

The count of eight components, six stable fractions, two unavailable components and repeated Bhakoot and Nadi examples all match. No total is invented. Naming Vashya and Yoni makes the missing total easier to understand. The long first sentence is harder to scan than the control, which also explains that only scores invariant across the day are shown. This is the most useful drafting idea in the sample.

### Unknown time · Nepali · Reject

| Deterministic summary | Groq GPT-OSS 120B draft |
| --- | --- |
| कुल अङ्क पुष्टि हुन सकेन। पुष्टि भएका अङ्क मात्र देखाइएका छन्। जन्म समय थाहा नभएमा दिनभरि उस्तै रहने अङ्क मात्र यहाँ देखाइन्छ।<br>**पूर्णाङ्कको तुलनामा सबैभन्दा बढी** वर्ण १/१, तारा ३/३, भकूट ७/७ दुई चन्द्र राशिबीचको अन्तरका आधारमा भकूटमा पूरा अङ्क प्राप्त भयो।<br>**पूर्णाङ्कको तुलनामा सबैभन्दा कम** गण ०/६, नाडी ०/८ नाडी एउटै भएकाले यस कूटमा अङ्क प्राप्त भएन।<br>**अन्य कूटका अङ्क** ग्रह मैत्री १/५ | वर्णको १ / १, तारा ३ / ३, ग्रह मैत्री १ / ५, गण ० / ६, भकूट ७ / ७ र नाडी ० / ८ देखिएका छन्; वश्य र योनि को अंकहरू उपलब्ध छैनन् किनभने जन्मसमय अज्ञात भएकाले तिनीहरूको सम्भावित चन्द्रस्थिति निर्धारण गर्न सकिँदैन। नियम अनुसार, भकूटले चन्द्र‑राशिको अनुकूल अन्तराल पाउँदा अधिकतम अंक (७ / ७) प्राप्त हुन्छ, जबकि नाडीमा समान समूह भए शून्य (० / ८) हुन्छ; वर्णमा दुलाहा‑दुलहीको समूह क्रम बराबर वा माथि भए पूर्ण अंक (१ / १) प्राप्त हुन्छ। कुल अंक गणना गर्न सम्भव छैन। |

All six stable fractions and the three repeated examples match. Both unavailable components are named and the total is withheld. The causal explanation is misleading. Possible Moon positions can be bounded, but the scores vary across them. The Varna explanation also leaves the direction of the comparison unclear. The control explains stability more accurately and avoids the repetitive causal phrasing.

## Verification and scope

The pinned scorer used synthetic Moon points of 42° and 325° for the higher case and 42° and 5° for the mixed case. The incomplete case used a synthetic 280°–293° window and a 28° point. These local inputs were excluded from the requests. The scorer returned 59 and 41 half-points respectively, then no total. Vashya and Yoni were ambiguous in the window. No partial sum was substituted.

The review checked digits in both scripts, words for counts and zero, denominators, order of totals, repeated and hypothetical fractions, explanations and time qualifications. The control used the existing score grouping and message catalogs. No response predicted relationship outcomes or recommended a personal decision. All six exceeded the requested 65 words using whitespace counts after removing spaces around fraction slashes.

On 21 December 2026 the account owner freshly confirmed global Zero Data Retention, free-only access, no paid fallback and sufficient quota. [Groq data controls](https://console.groq.com/docs/your-data) distinguish customer content from retained usage metadata. The run cost $0 under the confirmed free plan, without an independent invoice audit.

Six synchronous chat completions returned HTTP 200 and stopped normally. No probes, retries, repairs or substitutions were made. Provider usage was 2,311 prompt and 1,659 completion tokens, 3,970 total. The six ordered request bodies had combined SHA-256 digest `43bd5e948ee697903056bc9679f938827ee1679009c8d9810fa5dda45b080dfa`. Local pre-send reservations and results reconciled six for six. The run closed at 13:57:51 UTC.

The isolated operator requested original paragraphs with temperature 0.3, low reasoning effort and a 1,024-token completion cap. It supplied synthetic scores, maxima, available totals, timing uncertainty and paraphrased Nadi, Bhakoot and Varna rules. It asked for contrasting full and zero examples with exact fractions, no arithmetic, speculation, personal advice or predictions. Unlike the offline placeholder demonstration, this experiment let the model restate supplied numbers to test fidelity. No generated text entered the product. No private excerpts, identifiers, birth data or profiles were included. The existing fallback, release gates and approval records are unchanged.
