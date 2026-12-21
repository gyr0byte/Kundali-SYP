# Milan summary and offline composition study

The local academic workspace renders a rule-based summary below the score table. It uses the returned total only when the ordered components, rule identifiers, maxima, statuses, half-points and sum agree. Relative shares compare each verified score with its own maximum. Equal shares stay together. The explanation illustrates the largest maximum in each extreme group. A partial result compares available components only. No relationship threshold or additional scoring rule is introduced.

The release candidate at b14ef3a, the practitioner review process and all publication restrictions remain unchanged. The new wording describes existing rules. It carries no new practitioner endorsement.

## Synthetic demonstration

From frontend with Node 24, run `node --test e2e/milan-summary.test.mjs`. The study uses one synthetic comparison from the pinned scorer with Moon longitudes of 42° and 5° and approximate timing. The input to the composer contains only the eight scores and maxima, their relative groups, the verified total and maximum, existing localized Milan rule text and the conditional timing warning. No profile input is accepted.

The demonstration uses handwritten responses in both languages. It has no provider credentials, network transport, application route or activation switch. A separate authorized experiment can supply a model-bound chat completion function to `studyMilanDraft`. The model writes original prose around two component placeholders. The application retains ownership of names, numbers and caveats. Missing, malformed or truncated responses fall back. Even structurally valid drafts stay outside the UI.

## Evaluation after separate authorization

Record each actual completion as an AI-generated research draft, separately from handwritten fixtures and the rule-based control. Include failures in the denominator. Have bilingual reviewers compare each draft to the returned facts and the control.

- Check that the prose explains different Nadi groups and the Bhakoot sign gap correctly, in the requested language.
- Reject invented facts, score claims including spelled-out numbers, missing or reversed comparisons, interpretation beyond the pinned rules, advice and predictions.
- Evaluate clarity, natural phrasing and whether the draft adds explanatory value over the rule-based control with the same total and caveat.

Structural checks cannot establish semantic accuracy. No hosted generation, independent language assessment or practitioner approval is claimed here.
