import { divisionMethods, type Division } from "./kundali/divisional.ts";
import type { Result } from "./api/yogas";
import type { MilanRoles } from "./api/milan";
import type { PanchangInput } from "./api/panchang";
import type { LocalEvent } from "./api/calendar";
import type { TransitBody } from "./api/transits";

export type Selection =
  | { kind: "division"; id: string; division: Division }
  | { kind: "formation"; id: string; rule?: Result["rule"]["id"] }
  | { kind: "milan"; roles: MilanRoles }
  | { kind: "day"; day: PanchangInput }
  | { kind: "event"; month: Pick<PanchangInput, "calendar" | "date" | "timezone">;
      event: Pick<LocalEvent, "at_utc" | "body" | "event_type">; overlay?: string }
  | { kind: "ingress"; start: string; end: string; body: TransitBody; eventId: string };

const bodies = {
  sun: /\b(sun|surya)\b|सूर्य/, moon: /\b(moon|chandra|chandrama)\b|चन्द्र|चंद्र/,
  mercury: /\b(mercury|budha?)\b|बुध/, mars: /\b(mars|mangal)\b|मङ्गल|मंगल/,
  jupiter: /\b(jupiter|guru|brihaspati)\b|बृहस्पति|गुरु/, saturn: /\b(saturn|shani|sani)\b|शनि/,
  venus: /\b(venus|shukra|sukra)\b|शुक्र/, rahu: /\brahu\b|राहु/, ketu: /\bketu\b|केतु/,
  lagna: /\b(lagna|ascendant)\b|लग्न/,
};
const formations = {
  gajakesari: /gaja\s*kesa?ri|गजकेसरी/, budhaditya: /budh[aā]\s*ditya|बुधादित्य/,
  ruchaka: /ruchak|रुचक/, bhadra: /bhadra|भद्र/, hamsa: /ha[mn]sa|हंस/,
  malavya: /malavya|मालव्य/, shasha: /shasha|शश/, chandra_mangala: /chandra\s*mangal|चन्द्रमङ्गल|चन्द्रमंगल/,
  manglik: /ma+n?g[al]*ik|kuja|मा[ङं्]*गलिक|मांगलिक|मङ्गलिक|मङ्गलको भाव/,
};
const components = {
  varna: /varna|वर्ण/, vashya: /va[st]h?ya|वश्य/, tara: /\btara\b|तारा/, yoni: /yoni|योनि/,
  graha_maitri: /maitri|मैत्री/, gana: /\bga[nṇ]a\b|गण(?!ना)/, bhakoot: /bhak[ou]+t|भकूट/, nadi: /na[ad]+[iī]|नाडी/,
};
const dayTopics = {
  sun: /sunrise|sunset|sury[ao]|सूर्य|घाम/, changes: /transition|change|badlin|फेरि|परिवर्तन|बदल/,
  tithi: /tithi|तिथि/, yoga: /yoga?|योग/, nakshatra: /nakshatra|नक्षत्र/, karana: /karan|करण/,
  vara: /weekday|vara|baar|वार|बार/,
};

function matches(patterns: Record<string, RegExp>, q: string) {
  return Object.keys(patterns).filter(key => patterns[key].test(q));
}

// Only route explicit chart subjects away from the existing natal conversation.
export function chartSelection(question: string, id: string): Selection | undefined {
  const q = question.toLowerCase().replace(/[०-९]/g, digit => String(digit.charCodeAt(0) - 2406));
  const divisions = [...q.matchAll(/\bd[\s-]?(\d+)\b/g)];
  if (divisions.length === 1) {
    const division = "d" + divisions[0][1];
    if (Object.hasOwn(divisionMethods, division)) return { kind: "division", id, division: division as Division };
  }
  if (!divisions.length && (matches(formations, q).length || /which yogas|कुन योग|kun yog/.test(q)))
    return { kind: "formation", id };
}

export type Request = { selection: Selection; topics: string[]; choices?: string[]; issue?: "choose" | "scope" | "unsupported" };
export function resolveQuestion(selection: Selection, question: string, previous: string[] = []): Request {
  const q = question.toLowerCase().replace(/[०-९]/g, digit => String(digit.charCodeAt(0) - 2406));
  const stop = (issue: Request["issue"]): Request => ({ selection, topics: [], issue });
  if (/predict|future|should i|should we|marry|reject|accept|remed|meaning|interpret|फल|भविष्य|विवाह|बिहे|उपाय|bihe|bhavish|artha|अर्थ/.test(q))
    return stop("unsupported");
  if (/another|other profile|different chart|different profile|someone else|swap|reverse|tomorrow|yesterday|today|हिजो|आज|भोलि|bholi|aaja|साट|अर्को|\d{1,4}[-/]\d|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w* \d/i.test(q))
    return stop("scope");
  const divisions = [...q.matchAll(/\bd[\s-]?(\d+)\b/g)].map(m => "d" + m[1]);
  if (/\b(profile|change roles|change chart|other chart|switch account)\b|प्रोफाइल|फेर्न|\b\w+['\u2019]s (moon|sun|mars|chart|d\d+)/.test(q))
    return stop("scope");
  if (divisions.length > 1) {
    if (selection.kind !== "division" || divisions.some(d => !Object.hasOwn(divisionMethods, d))) return stop("scope");
    const names = matches(bodies, q);
    return { ...stop("choose"), choices: divisions.map(d => [d.toUpperCase(), ...names].join(" ")) };
  }
  const division = divisions[0];
  let current = selection;
  if (division && !(division === "d1" && selection.kind === "formation")) {
    if (selection.kind !== "division" || !Object.hasOwn(divisionMethods, division)) return stop("scope");
    current = { ...selection, division: division as Division };
  }
  if (/^(in nepali|in english|नेपालीमा|अंग्रेजीमा|nepali ma)[?.।]*$/.test(q) && previous.length)
    return { selection, topics: previous };
  const follow = /^(and |ani |अनि )?(why|how|किन|कसरी|kina|kasari|rule|evidence|प्रमाण|नियम|house|भाव|ghar|sign|राशि|rashi|explain|details|tell me more|what about it)[ ?।!]*$/i.test(q);
  const all = /all\b|overview|summary|sabai|सबै|सारांश/.test(q);
  let topics: string[] = [];
  switch (selection.kind) {
    case "division":
      if (/switch profile|natal|birth chart|जन्म|yoga|योग|dasha|दशा|nakshatra|नक्षत्र/.test(q)) return stop("scope");
      topics = matches(bodies, q);
      if (/method|calculated|uncertain|विधि|गणना|अनिश्चित|kasari/.test(q)) topics.push("method");
      if (!topics.length && (all || /placements|ग्रहहरू/.test(q))) topics = ["all"];
      if (!topics.length && division && /^(?:switch to |no,? |actually |होइन,? )?(?:d[ -]?\d+)(?: please| मा)?[?!.।]*$/.test(q))
        topics = previous.length ? previous : ["all"];
      break;
    case "formation":
      topics = matches(formations, q);
      if (!topics.length && (all || /^(which yogas|कुन योग|kun yog)/.test(q))) topics = ["all"];
      if (!topics.length && selection.rule && !previous.includes("all") && previous.length < 2 && (follow || /^(?:is it present|condition|formation|detected|कसरी बन्छ|अवस्था)[?।!]*$/.test(q)))
        topics = previous.length ? previous : [selection.rule];
      break;
    case "milan":
      topics = matches(components, q);
      if (/high|low|strong|weak|badi|dherai|kam\b|कम|बढी|धेरै/.test(q)) topics.push("shares");
      if (/total|score|incomplete|kati|जम्मा|कुल|अपूर्ण|कति/.test(q) && (!topics.length || /total|जम्मा|कुल/.test(q))) topics.push("total");
      if (all) topics = ["all"];
      break;
    case "day":
      if (matches(formations, q).length || /natal|जन्म|\btransits?\b|gochar|गोचर/.test(q)) return stop("scope");
      topics = matches(dayTopics, q);
      if (all || /panchang|पञ्चाङ्ग/.test(q)) topics = ["all"];
      break;
    case "event":
    case "ingress": {
      const body = selection.kind === "event" ? selection.event.body : selection.body;
      const overlay = /overlay|house|natal|ghar|भाव|लग्न/.test(q);
      if (matches(bodies, q).some(b => b !== body && !(overlay && (b === "lagna" || b === "moon")))) return stop("scope");
      const type = selection.kind === "event" ? selection.event.event_type : "ingress";
      if ((type === "ingress" && /station/.test(q)) || (type !== "ingress" && /ingress/.test(q))) return stop("scope");
      if (overlay) topics.push("overlay");
      if (!topics.length && /when|time|event|station|ingress|transit|sign|gochar|kahile|kati|कहिले|समय|गोचर|प्रवेश|राशि|घटना/.test(q)) topics.push("event");
      break;
    }
  }
  if (!topics.length && follow) {
    if (previous.length > 1 || previous.includes("all")) return stop("choose");
    topics = previous;
  }
  if (!topics.length) return stop("choose");
  if (current.kind === "formation") {
    const rule = topics[0] as keyof typeof formations;
    current = { ...current, rule: topics.length === 1 && Object.hasOwn(formations, rule) ? rule : undefined };
  }
  return { selection: current, topics };
}
