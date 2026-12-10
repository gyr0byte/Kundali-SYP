import { useState, type FormEvent, type ReactNode } from "react";
import en from "@/i18n/contribution.en.json";
import ne from "@/i18n/contribution.ne.json";
import type { ChatTarget, DashaChatTarget } from "@/lib/api/chat";
import type { ContributionAuthor, ContributionContent, ContributionRevision, Decision } from "@/lib/api/contributions";
import { NAKSHATRA_NE, PLANET_LABELS, ZODIAC_SIGNS } from "@/lib/kundali/constants";
import type { Locale } from "@/lib/kundali/types";

export const contributionMessages = { en, ne } satisfies Record<Locale, typeof en>;
export const sheet = "role-sheet min-w-0 rounded border border-[var(--kundali-border)] bg-white p-4 sm:p-6";
export const button = "inline-flex min-h-11 items-center rounded border border-[var(--kundali-border)] bg-white px-3 py-2 text-sm font-semibold text-[var(--kundali-navy)] hover:bg-[var(--kundali-strip)] disabled:opacity-60";
export const primary = "min-h-11 rounded bg-[var(--kundali-navy)] px-4 py-2 text-sm font-semibold text-white hover:bg-[var(--kundali-navy-hover)] disabled:opacity-60";
export const heading = "role-panel-title text-lg font-semibold text-[var(--kundali-navy)]";
const control = "mt-1 block min-h-11 w-full min-w-0 rounded border border-[var(--kundali-border)] bg-white px-3 py-2 text-base";
const label = "block min-w-0 text-sm font-semibold";
const topics = ["planet_general", "sign_general", "house_general", "planet_in_house", "planet_in_sign", "nakshatra", "pada", "dasha"] as const;
const levels = ["MD", "AD", "PD"] as const;
const planets = Object.keys(PLANET_LABELS).filter((name) => name !== "Lagna");
const decisions = { accepted: "acceptAction", changes_requested: "reviseAction", rejected: "rejectAction" } as const;
const declaration = ["original", "permission", "scopeConsent", "creditConsent"] as const;
type Topic = ChatTarget["topic"];
type Planet = DashaChatTarget["lord"];

function text(form: FormData, key: string) {
  return String(form.get(key) ?? "").trim();
}

function readTarget(topic: Topic, form: FormData): ChatTarget {
  const planet = text(form, "planet") as Planet;
  const sign = text(form, "sign") as Extract<ChatTarget, { topic: "sign_general" }>["sign"];
  const house = Number(form.get("house"));
  const nakshatra = text(form, "nakshatra");
  switch (topic) {
    case "planet_general": return { topic, planet };
    case "house_general": return { topic, house };
    case "sign_general": return { topic, sign };
    case "planet_in_house": return { topic, planet, house };
    case "planet_in_sign": return { topic, planet, sign };
    case "nakshatra": return { topic, body: planet, nakshatra };
    case "pada": return { topic, body: planet, nakshatra, pada: Number(form.get("pada")) };
    case "dasha": return {
      topic, method: "vimshottari-v1", level: text(form, "level") as DashaChatTarget["level"],
      lord: text(form, "lord") as Planet, parent_lord: (text(form, "parent_lord") || null) as Planet | null,
    };
  }
}

function SelectField({ name, title, initial, children }: {
  name: string; title: string; initial?: string | number; children: ReactNode;
}) {
  return <label className={label}>{title}<select className={control} name={name} defaultValue={initial}>{children}</select></label>;
}

export function DraftForm({ locale, content, busy, fromReview = false, onSave, onCancel }: {
  locale: Locale; content?: ContributionContent; busy: boolean;
  fromReview?: boolean;
  onSave: (content: ContributionContent) => void; onCancel: () => void;
}) {
  const t = contributionMessages[locale];
  const target = content?.applicability;
  const [topic, setTopic] = useState<Topic>(target?.topic ?? "planet_general");
  const [level, setLevel] = useState<DashaChatTarget["level"]>(target?.topic === "dasha" ? target.level : "MD");
  const number = new Intl.NumberFormat(locale);
  const planetOptions = planets.map((name) => <option key={name} value={name}>{PLANET_LABELS[name][locale]}</option>);
  const numberOptions = (length: number) => Array.from({ length }, (_, index) => (
    <option key={index} value={index + 1}>{number.format(index + 1)}</option>
  ));
  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    onSave({
      title: text(fields, "title"), language: text(fields, "language") as Locale,
      passage: text(fields, "passage"), applicability: readTarget(topic, fields),
      convention: text(fields, "convention") || null, reference: text(fields, "reference") || null,
      limitations: text(fields, "limitations"),
    });
  }
  return (
    <form onSubmit={save} className="mt-4">
      <fieldset disabled={busy} className="grid min-w-0 gap-4">
        <p className="text-sm text-[var(--kundali-muted)]">{fromReview ? t.reviewGuidance : t.guidance}</p>
        <div className="grid gap-4 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
          <label className={label}>{t.title}<input autoFocus className={control} name="title" required maxLength={160} defaultValue={content?.title} /></label>
          <SelectField name="language" title={t.language} initial={content?.language ?? locale}>
            <option value="en" lang="en">{t.en}</option><option value="ne">{t.ne}</option>
          </SelectField>
        </div>
        <label className={label}>{t.passage}<textarea className={control} name="passage" rows={6} required maxLength={3000} defaultValue={content?.passage} /></label>
        <fieldset className="grid min-w-0 gap-3 rounded border border-[var(--kundali-border)] px-3 pb-3 sm:grid-cols-2">
          <legend className="px-1 text-sm font-semibold">{t.topic}</legend>
          <label className={label}>{t.topic}
            <select className={control} name="topic" value={topic} onChange={(event) => setTopic(event.target.value as Topic)}>
              {topics.map((item) => <option key={item} value={item}>{t[item]}</option>)}
            </select>
          </label>
          {(["planet_general", "planet_in_house", "planet_in_sign", "nakshatra", "pada"] as Topic[]).includes(topic) && (
            <SelectField name="planet" title={t.planet} initial={target && ("planet" in target ? target.planet : "body" in target ? target.body : undefined)}>{planetOptions}</SelectField>
          )}
          {(topic === "sign_general" || topic === "planet_in_sign") && (
            <SelectField name="sign" title={t.sign} initial={target && "sign" in target ? target.sign : undefined}>
              {ZODIAC_SIGNS.map((sign) => <option key={sign.en} value={sign.en}>{sign[locale]}</option>)}
            </SelectField>
          )}
          {(topic === "house_general" || topic === "planet_in_house") && (
            <SelectField name="house" title={t.house} initial={target && "house" in target ? target.house : undefined}>{numberOptions(12)}</SelectField>
          )}
          {(topic === "nakshatra" || topic === "pada") && (
            <SelectField name="nakshatra" title={t.nakshatraName} initial={target && "nakshatra" in target ? target.nakshatra : undefined}>
              {Object.entries(NAKSHATRA_NE).map(([name, translated]) => <option key={name} value={name}>{locale === "ne" ? translated : name}</option>)}
            </SelectField>
          )}
          {topic === "pada" && <SelectField name="pada" title={t.padaNumber} initial={target?.topic === "pada" ? target.pada : undefined}>{numberOptions(4)}</SelectField>}
          {topic === "dasha" && <>
            <label className={label}>{t.level}
              <select className={control} name="level" value={level} onChange={(event) => setLevel(event.target.value as DashaChatTarget["level"])}>
                {levels.map((item) => <option key={item} value={item}>{t[item]}</option>)}
              </select>
            </label>
            <SelectField name="lord" title={t.lord} initial={target?.topic === "dasha" ? target.lord : undefined}>{planetOptions}</SelectField>
            {level !== "MD" && <SelectField name="parent_lord" title={t.parentLord} initial={target?.topic === "dasha" ? target.parent_lord ?? "" : ""}>
              <option value="">{t.none}</option>{planetOptions}
            </SelectField>}
          </>}
        </fieldset>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className={label}>{t.convention}<input className={control} name="convention" maxLength={160} defaultValue={content?.convention ?? ""} /></label>
          <label className={label}>{t.reference}<input className={control} name="reference" maxLength={300} defaultValue={content?.reference ?? ""} /></label>
        </div>
        <label className={label}>{t.limitations}<textarea className={control} name="limitations" rows={3} required maxLength={1000} defaultValue={content?.limitations} /></label>
        {fromReview && <label className="flex min-h-11 items-start gap-3 text-sm">
          <input type="checkbox" className="mt-1 size-5 shrink-0 accent-[var(--kundali-navy)]" required />{t.reviewConfirm}
        </label>}
        <div className="flex flex-wrap gap-2"><button className={primary} type="submit">{t.save}</button><button className={button} type="button" onClick={onCancel}>{t.cancel}</button></div>
      </fieldset>
    </form>
  );
}

function displayTarget(target: ChatTarget, locale: Locale) {
  const t = contributionMessages[locale];
  const digits = new Intl.NumberFormat(locale);
  const fields = [t[target.topic]];
  if ("planet" in target) fields.push(PLANET_LABELS[target.planet][locale]);
  if ("sign" in target) fields.push(ZODIAC_SIGNS.find((sign) => sign.en === target.sign)?.[locale] ?? target.sign);
  if ("house" in target) fields.push(digits.format(target.house));
  if ("body" in target) fields.push(PLANET_LABELS[target.body][locale], locale === "ne" ? NAKSHATRA_NE[target.nakshatra] : target.nakshatra);
  if ("pada" in target) fields.push(digits.format(target.pada));
  if (target.topic === "dasha") {
    fields.push(t[target.level], PLANET_LABELS[target.lord][locale]);
    if (target.parent_lord) fields.push(`${t.parentLord} (${PLANET_LABELS[target.parent_lord][locale]})`);
  }
  return fields.join(" · ");
}

function Fact({ title, children, lang }: { title: string; children: ReactNode; lang?: string }) {
  return <div className="min-w-0"><dt className="text-sm font-semibold text-[var(--kundali-navy)]">{title}</dt><dd lang={lang} className="whitespace-pre-wrap break-words">{children}</dd></div>;
}

export function ContentDetails({ locale, content }: { locale: Locale; content: ContributionContent }) {
  const t = contributionMessages[locale];
  return <dl className="grid gap-3 text-sm">
    <Fact title={t.language}>{t[content.language]}</Fact>
    <Fact title={t.topic}>{displayTarget(content.applicability, locale)}</Fact>
    <Fact title={t.passage} lang={content.language}>{content.passage}</Fact>
    <Fact title={t.limitations} lang={content.language}>{content.limitations}</Fact>
    {content.convention && <Fact title={t.convention} lang={content.language}>{content.convention}</Fact>}
    {content.reference && <Fact title={t.reference} lang={content.language}>{content.reference}</Fact>}
  </dl>;
}

export function RevisionDetails({ locale, revision }: { locale: Locale; revision: ContributionRevision }) {
  const t = contributionMessages[locale];
  const { rights, editorial } = revision;
  const date = new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "short" });
  return <div className="grid gap-4">
    <ContentDetails locale={locale} content={revision.content} />
    <div className="grid gap-3 rounded border border-[var(--kundali-border)] bg-[var(--kundali-strip)] p-3 text-sm">
      <h3 className="font-semibold text-[var(--kundali-navy)]">{t.rights}</h3>
      <p>{t.rightsRecorded}</p>
      <dl className="grid gap-3 sm:grid-cols-2">
        <Fact title={t.contributor}>{rights.attribution}</Fact>
        <Fact title={t.credential}>{date.format(new Date(rights.credential_approved_at))}</Fact>
        <Fact title={t.terms}><code>{rights.terms_version}</code></Fact>
        <Fact title={t.acceptedAt}>{date.format(new Date(rights.accepted_at))}</Fact>
        <Fact title={t.scope}>{t.scopeBody}</Fact>
        <Fact title={t.digest}><code className="break-all">{rights.digest}</code></Fact>
      </dl>
    </div>
    {editorial && <dl className="grid gap-2 text-sm">
      <Fact title={t.decision}>{t[editorial.decision]} · {date.format(new Date(editorial.decided_at))}</Fact>
      {editorial.reason && <Fact title={t.feedback}>{editorial.reason}</Fact>}
    </dl>}
  </div>;
}

export function SubmissionForm({ locale, author, busy, onSubmit }: {
  locale: Locale; author: ContributionAuthor; busy: boolean; onSubmit: () => void;
}) {
  const t = contributionMessages[locale];
  return <form onSubmit={(event) => { event.preventDefault(); onSubmit(); }} className="rounded border border-[var(--kundali-border)] bg-[var(--kundali-strip)] px-3 pb-3">
    <fieldset disabled={busy} className="grid min-w-0 gap-3 text-sm">
      <legend className="py-3 font-semibold text-[var(--kundali-navy)]">{t.rights}</legend>
      <dl><Fact title={t.attribution}>{author.attribution}</Fact><Fact title={t.terms}><code>{author.terms_version}</code></Fact></dl>
      <p>{t.scopeBody}</p>
      {declaration.map((item) => <label key={item} className="flex min-h-11 items-start gap-3">
        <input type="checkbox" className="mt-1 size-5 shrink-0 accent-[var(--kundali-navy)]" required />{t[item]}
      </label>)}
      <button className={`${primary} justify-self-start`} type="submit">{t.submit}</button>
    </fieldset>
  </form>;
}

export function DecisionForm({ locale, busy, onDecision }: {
  locale: Locale; busy: boolean; onDecision: (decision: Decision, reason: string) => void;
}) {
  const t = contributionMessages[locale];
  const [decision, setDecision] = useState<Decision | "">("");
  return <form onSubmit={(event) => {
    event.preventDefault();
    if (decision) onDecision(decision, text(new FormData(event.currentTarget), "reason"));
  }}>
    <fieldset disabled={busy} className="grid min-w-0 gap-3 rounded border border-[var(--kundali-border)] px-3 pb-3">
      <legend className="px-1 text-sm font-semibold">{t.decision}</legend>
      <p className="text-sm text-[var(--kundali-muted)]">{t.decisionBody}</p>
      <label className={label}>{t.decision}
        <select value={decision} required className={control} onChange={(event) => setDecision(event.target.value as Decision | "")}>
          <option value="">{t.none}</option>
          {Object.entries(decisions).map(([id, message]) => <option key={id} value={id}>{t[message]}</option>)}
        </select>
      </label>
      <label className={label}>{t.feedback}<textarea name="reason" className={control} required={decision === "changes_requested" || decision === "rejected"} maxLength={1000} rows={3} /></label>
      <button className={`${primary} justify-self-start`} type="submit">{t.recordDecision}</button>
    </fieldset>
  </form>;
}
