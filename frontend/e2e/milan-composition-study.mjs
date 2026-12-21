// Offline study only. No browser import, credentials, provider selection or live transport.
import en from "../src/i18n/milan.en.json" with { type: "json" };
import ne from "../src/i18n/milan.ne.json" with { type: "json" };
import { milanRules, summarizeMilan } from "../src/lib/milan-summary.ts";

// score_milan with synthetic Moon points 42° and 5°, pinned Maitreya tables.
// Only the fixed score vector enters this study. There is no caller-supplied profile or text.
export function syntheticMilan() {
  return {
    certainty: "conditional",
    total_half_points: 41,
    components: Object.entries(milanRules).map(([id, rule], i) => ({
      id, rule, max_half_points: 2 * (i + 1), half_points: [2, 4, 3, 2, 4, 10, 0, 16][i],
      status: "established", reason: null,
    })),
  };
}

// Accept a chat-completions client seam for a later, separately authorized study.
// The checked-in demonstration supplies an in-memory test double only.
export async function studyMilanDraft(locale, complete) {
  const copy = locale === "en" ? en : locale === "ne" ? ne : null;
  if (!copy) throw new RangeError("Unsupported language");
  const { parts, groups, total } = summarizeMilan(syntheticMilan());
  const fallback = { status: "rule-based", draft: null };
  if (!complete || total === null) return fallback;
  const facts = {
    total, maximum: 36, uncertainty: copy.conditional,
    scores: parts.map(({ id, rule, half_points, max_half_points }) => ({
      id, score: half_points / 2, maximum: max_half_points / 2,
      explanation: copy.rules[rule],
      share: groups.find(group => group.items.some(item => item.id === id)).label,
    })),
  };
  const request = {
    messages: [
      { role: "system", content: [
        "Compose one original short paragraph in " + (locale === "ne" ? "Nepali" : "English") + ".",
        "Explain why the highest-share [nadi] and lowest-share [bhakoot] differ using only the supplied rules.",
        "Use those exact bracketed placeholders once each. The renderer supplies names, scores, total and time caveat.",
        "Do not calculate, quote or change numbers. No other claims, interpretation, advice, predictions or recommendations.",
        "Return JSON with only the string field prose.",
      ].join(" ") },
      { role: "user", content: JSON.stringify(facts) },
    ],
    response_format: { type: "json_object" },
    max_tokens: 350,
  };
  try {
    const response = await complete(request);
    const choice = response.choices[0];
    if (choice.finish_reason !== "stop") return fallback;
    const output = JSON.parse(choice.message.content);
    const prose = output.prose;
    if (Object.keys(output).length !== 1 || typeof prose !== "string" || prose.length > 420 ||
        !/^[\p{L}\p{M} ,.'’।\[\]-]+$/u.test(prose)) return fallback;
    if (!prose.includes("[nadi]") || !prose.includes("[bhakoot]")) return fallback;
    const plain = prose.replace("[nadi]", "").replace("[bhakoot]", "");
    if (plain.includes("[") || plain.includes("]") ||
        !(locale === "ne" ? /\p{Script=Devanagari}/u : /[a-z]/i).test(plain)) return fallback;
    // Structural checks cannot establish semantic fidelity. Never return display content.
    return { status: "requires-human-review", draft: prose, facts };
  } catch {
    return fallback;
  }
}
