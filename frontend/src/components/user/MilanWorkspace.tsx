"use client";

import { useEffect, useId, useState } from "react";
import { createTranslator } from "next-intl";
import { ApiClientError } from "@/lib/api/client";
import type { MilanResult, MilanRoles as Roles, MilanSelection as Selection } from "@/lib/api/milan";
import type { BirthProfile, ChartHistoryItem, Locale } from "@/lib/kundali/types";
import { summarizeMilan } from "@/lib/milan-summary";
import en from "@/i18n/milan.en.json";
import ne from "@/i18n/milan.ne.json";
import { useTransitRequest } from "./TransitCommon";

export const milanMessages = { en, ne };
const messages = milanMessages;
type Copy = typeof en;
type Profile = Pick<BirthProfile, "id" | "label"> & Partial<Pick<BirthProfile, "updated_at">>;
type LoadSnapshots = (profileId: string, signal: AbortSignal) => Promise<ChartHistoryItem[]>;
type History = { status: "idle" | "loading" | "error" } | { status: "ready"; items: readonly ChartHistoryItem[] };

type WorkspaceProps = {
  sessionKey: string;
  locale: Locale;
  profiles: readonly Profile[];
  snapshots?: readonly ChartHistoryItem[];
  loadSnapshots?: LoadSnapshots;
  loadingProfiles?: boolean;
  withinWorkspacePage?: boolean;
  compare: (roles: Roles, signal: AbortSignal) => Promise<MilanResult>;
};

const emptySelection: Selection = { profile_id: "", snapshot_id: "" };

function eligibleSnapshot(item: ChartHistoryItem) {
  const meta = item.metadata;
  return item.is_current_profile_revision && meta?.ephemeris_source === "swieph" && (
    (item.schema_version === 1 && ["0.2.0", "0.2.1"].includes(meta.engine) && meta.time_certainty !== "unknown") ||
    (item.schema_version === 2 && meta.engine === "moon-civil-window-v1" && meta.time_certainty === "unknown")
  );
}

function useMilanHistory(profile: Profile | undefined, load?: LoadSnapshots): History {
  const id = profile?.id;
  const key = id ? JSON.stringify([id, profile.updated_at]) : null;
  const [loaded, setLoaded] = useState<{ key: string; history: History }>();
  useEffect(() => {
    if (!id || !key || !load) return;
    const request = new AbortController();
    void load(id, request.signal).then(
      (items) => { if (!request.signal.aborted) setLoaded({ key, history: { status: "ready", items } }); },
      () => { if (!request.signal.aborted) setLoaded({ key, history: { status: "error" } }); },
    );
    return () => request.abort();
  }, [id, key, load]);
  if (!key || !load) return { status: "idle" };
  return loaded?.key === key ? loaded.history : { status: "loading" };
}

function RoleSelection({ role, selection, profiles, snapshots, history, stale, locale, onChange }: {
  role: keyof Roles;
  selection: Selection;
  profiles: readonly Profile[];
  snapshots: readonly ChartHistoryItem[];
  history: History["status"];
  stale: boolean;
  locale: Locale;
  onChange: (selection: Selection) => void;
}) {
  const id = useId();
  const m = messages[locale];
  const t = createTranslator({ locale, messages: m });
  const date = new Intl.DateTimeFormat("en-GB", {
    dateStyle: "short", timeStyle: "short", timeZone: "UTC",
    numberingSystem: locale === "ne" ? "deva" : "latn",
  });
  const status = history === "loading" ? m.loadingSnapshots : history === "error" ? m.historyError :
    stale ? m.issues.stale_snapshot : selection.profile_id && !snapshots.length ? m.noSnapshots : null;
  return (
    <fieldset>
      <legend>{m[role]}</legend>
      <label htmlFor={`${id}-profile`}>{m.profile}</label>
      <select id={`${id}-profile`} name={`${role}_profile`} value={selection.profile_id}
        onChange={(event) => onChange({ profile_id: event.target.value, snapshot_id: "" })}>
        <option value="">{m.chooseProfile}</option>
        {profiles.map((profile) => <option key={profile.id} value={profile.id}>{profile.label}</option>)}
      </select>
      <label htmlFor={`${id}-chart`}>{m.snapshot}</label>
      <select id={`${id}-chart`} name={`${role}_snapshot`} value={stale ? "" : selection.snapshot_id}
        disabled={snapshots.length === 0}
        aria-describedby={status ? `${id}-empty` : undefined}
        onChange={(event) => onChange({ ...selection, snapshot_id: event.target.value })}>
        <option value="">{m.chooseSnapshot}</option>
        {snapshots.map((item) => item.metadata && (
          <option key={item.snapshot_id} value={item.snapshot_id}>
            {t("snapshotOption", {
              date: `${date.format(new Date(item.created_at))} UTC`,
              certainty: m[item.metadata.time_certainty],
              ayanamsha: item.metadata.ayanamsha,
              version: item.metadata.engine,
            })}
          </option>
        ))}
      </select>
      {status && <p id={`${id}-empty`} role="status">{status}</p>}
    </fieldset>
  );
}

function Comparison({ result, locale, hasUnknownTime, hasApproximateTime }: { result: MilanResult; locale: Locale; hasUnknownTime: boolean; hasApproximateTime: boolean }) {
  const m = messages[locale];
  const t = createTranslator({ locale, messages: m });
  const format = new Intl.NumberFormat("en", { numberingSystem: locale === "ne" ? "deva" : "latn" });
  const { total, groups, parts, unavailable } = summarizeMilan(result);
  const summary = m.summary;
  const summaryId = useId();
  const listNames = (ids: (keyof Copy["kootas"])[]) => {
    const names = ids.map(id => m.kootas[id]);
    return names.length === 1 ? names[0] : t("summary.list", {
      first: names.slice(0, -1).join(", "), last: names[names.length - 1],
    });
  };
  const overview = [
    total !== null ? t("summary.total", {
      total: format.format(total),
      full: format.format(parts.filter(part => part.half_points === part.max_half_points).length),
    }) : parts.length ? summary.incomplete : summary.none,
    ...Array.from(unavailable, ([reason, ids]) => Object.hasOwn(summary.reasons, reason) &&
      t(`summary.reasons.${reason}`, { names: listNames(ids) })),
    (hasApproximateTime || result.certainty === "conditional") && summary.approximate,
    hasUnknownTime && summary.unknown,
  ].filter(Boolean).join(" ");
  const explanation = (part: typeof parts[number]) => {
    if (part.half_points !== 0 && part.half_points !== part.max_half_points) return summary.explains[part.id];
    if (part.id === "nadi") return part.half_points ? summary.nadiFull : summary.nadiZero;
    if (part.id === "bhakoot") return part.half_points ? summary.bhakootFull : summary.bhakootZero;
    return summary.explains[part.id];
  };
  return (
    <section className="milan-result" aria-label={m.breakdown}>
      <h3>{total !== null ? t("total", {
        score: format.format(total), maximum: format.format(36),
      }) : m.noTotal}</h3>
      {hasApproximateTime && <p className="milan-conditional">{m.conditional}</p>}
      {hasUnknownTime && <p className="milan-conditional">{m.conditionalWindow}</p>}
      <p>{t("method", { name: result.methodology })}<br />{t("revision", { revision: result.methodology_revision })}</p>
      <table>
        <caption className="milan-visually-hidden">{m.breakdown}</caption>
        <thead><tr><th scope="col">{m.component}</th><th scope="col">{m.points}</th>
          <th scope="col">{m.maximum}</th></tr></thead>
        <tbody>
          {result.components.map((part) => (
            <tr key={part.id}>
              <th scope="row">{m.kootas[part.id]}<small>{m.rules[part.rule]}</small></th>
              <td>{part.half_points === null ? <>{m.unavailable}
                {part.reason && <small>{part.id === "yoni" && part.reason === "invalid_classification" ? m.yoniLimit : m.reasons[part.reason]}</small>}</> : <span>{format.format(part.half_points / 2)}</span>}</td>
              <td>{format.format(part.max_half_points / 2)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <section className="milan-summary" aria-labelledby={summaryId}>
        <div className="milan-summary-heading">
          <h4 id={summaryId}>{summary.title}</h4>
          <small>{summary.source}</small>
        </div>
        <p>{overview}</p>
        <div className="milan-summary-groups">
          {groups.map(({ label, items }) => (
            <div key={label} className={label === "between" ? "milan-summary-other" : undefined}>
              <h5>{summary[label]}</h5>
              <p>{items.map(({ id, half_points, max_half_points }, index) => (
                <span key={id}>{index > 0 && ", "}{m.kootas[id]}{"\u00a0"}
                  <bdi>{format.format(half_points / 2)}/{format.format(max_half_points / 2)}</bdi>
                </span>
              ))}</p>
              {label !== "between" && <p>{explanation(items[items.length - 1])}</p>}
            </div>
          ))}
        </div>
      </section>
    </section>
  );
}

function BoundWorkspace({ locale, profiles, snapshots, loadSnapshots, loadingProfiles, withinWorkspacePage, compare }: WorkspaceProps) {
  const title = useId();
  const m = messages[locale];
  const [roles, setRoles] = useState<Roles>({ bride: emptySelection, groom: emptySelection });
  const { state, run, clear, blocked } = useTransitRequest<{ selection: string; result: MilanResult }>();
  // Track histories by profile order so swapping roles preserves the loaded snapshots.
  const [first, second] = [roles.bride.profile_id, roles.groom.profile_id].sort();
  const firstHistory = useMilanHistory(profiles.find((profile) => profile.id === first), loadSnapshots);
  const secondHistory = useMilanHistory(profiles.find((profile) => profile.id === second && first !== second), loadSnapshots);
  const historyFor = (role: keyof Roles) => roles[role].profile_id === first ? firstHistory : secondHistory;
  const byRole = (role: keyof Roles) => {
    const history = historyFor(role);
    const items = history.status === "ready" ? history.items : snapshots ?? [];
    return items.filter((item) => item.profile_id === roles[role].profile_id && eligibleSnapshot(item));
  };
  const brideCharts = byRole("bride");
  const groomCharts = byRole("groom");
  const selected = (role: keyof Roles, items: ChartHistoryItem[]) => (
    profiles.some((profile) => profile.id === roles[role].profile_id)
      ? items.find((item) => item.snapshot_id === roles[role].snapshot_id)
      : undefined
  );
  const bride = selected("bride", brideCharts);
  const groom = selected("groom", groomCharts);
  const repeated = Boolean(roles.bride.profile_id && roles.bride.profile_id === roles.groom.profile_id);
  const selection = bride && groom && !repeated
    ? JSON.stringify([bride.profile_id, bride.snapshot_id, bride.profile_revision,
        groom.profile_id, groom.snapshot_id, groom.profile_revision])
    : null;
  const error = state.status === "error" ? state.error : null;
  const issue = error instanceof ApiClientError ? error.status === 404 ? "missing" : error.responseCode : null;
  const errorLabel = issue && Object.hasOwn(m.issues, issue)
    ? m.issues[issue as keyof Copy["issues"]] : m.issues.fallback;

  return (
    <section className="milan-workspace" data-heritage-surface="light" lang={locale} aria-labelledby={title}>
      <header><h2 id={title} className={withinWorkspacePage ? "milan-visually-hidden" : undefined}>{m.title}</h2>
        <p>{m.demo}</p>{!withinWorkspacePage && <p>{m.intro}</p>}<p>{m.framing}</p></header>
      <form onSubmit={(event) => {
        event.preventDefault();
        if (selection) void run(async (signal) => {
          try {
            return { selection, result: await compare(roles, signal) };
          } catch (error) {
            // A pair-level rejection cannot identify which saved chart changed.
            if (!signal.aborted && error instanceof ApiClientError &&
                (error.status === 404 || error.responseCode === "stale_snapshot")) {
              setRoles({ bride: emptySelection, groom: emptySelection });
            }
            throw error;
          }
        });
      }}>
        <div className="milan-roles">
          {(["bride", "groom"] as const).map((role) => (
            <RoleSelection key={role} role={role} selection={roles[role]} profiles={profiles}
              snapshots={role === "bride" ? brideCharts : groomCharts} history={historyFor(role).status}
              stale={Boolean(roles[role].snapshot_id && !(role === "bride" ? bride : groom))}
              locale={locale} onChange={(next) => {
                clear();
                setRoles((current) => ({ ...current, [role]: next }));
              }} />
          ))}
        </div>
        <div aria-live="polite">
          {loadingProfiles ? <p>{m.loadingProfiles}</p> : profiles.length < 2 && <p>{m.needProfiles}</p>}
          {repeated && <p>{m.sameProfile}</p>}
          {state.status === "pending" && <p>{m.loading}</p>}
          {state.status === "error" && <p>{errorLabel}</p>}
        </div>
        <div className="milan-actions">
          <button type="submit" disabled={!selection || blocked || state.status === "pending"}>{m.compare}</button>
          <button type="button" disabled={!(roles.bride.profile_id && roles.groom.profile_id) || repeated}
            onClick={() => { clear(); setRoles((current) => ({ bride: current.groom, groom: current.bride })); }}>
            {m.reverse}
          </button>
        </div>
      </form>
      <div aria-live="polite">
        {state.status === "ready" && selection === state.value.selection &&
          <Comparison result={state.value.result} locale={locale}
            hasApproximateTime={bride?.metadata?.time_certainty === "approximate" || groom?.metadata?.time_certainty === "approximate"}
            hasUnknownTime={bride?.metadata?.time_certainty === "unknown" || groom?.metadata?.time_certainty === "unknown"} />}
      </div>
    </section>
  );
}

/** Mount within the owner-scoped, opted-in local demonstration. */
export function MilanWorkspace(props: WorkspaceProps) {
  return <BoundWorkspace key={props.sessionKey} {...props} />;
}
