"use client";

import { useId, useState } from "react";
import { createTranslator } from "next-intl";
import { ApiClientError } from "@/lib/api/client";
import type { BirthProfile, ChartHistoryItem, Locale } from "@/lib/kundali/types";
import en from "@/i18n/milan.en.json";
import ne from "@/i18n/milan.ne.json";
import { useTransitRequest } from "./TransitCommon";
import "./milan-workspace.css";

const messages = { en, ne };
type Copy = typeof en;
type Profile = Pick<BirthProfile, "id" | "label">;
type Selection = { profile_id: string; snapshot_id: string };
type Roles = { bride: Selection; groom: Selection };

export type MilanResult = {
  methodology: string;
  methodology_revision: string;
  certainty: "established" | "conditional" | "unavailable";
  total_half_points: number | null;
  components: {
    id: keyof Copy["kootas"];
    max_half_points: number;
    half_points: number | null;
    status: "established" | "unavailable";
    reason: keyof Copy["reasons"] | null;
  }[];
};

type WorkspaceProps = {
  sessionKey: string;
  locale: Locale;
  profiles: readonly Profile[];
  snapshots: readonly ChartHistoryItem[];
  compare: (roles: Roles, signal: AbortSignal) => Promise<MilanResult>;
};

const emptySelection: Selection = { profile_id: "", snapshot_id: "" };

function eligibleSnapshot(item: ChartHistoryItem) {
  const meta = item.metadata;
  return item.is_current_profile_revision && meta?.ephemeris_source === "swieph" && (
    (item.schema_version === 1 && meta.engine === "0.2.0" && meta.time_certainty !== "unknown") ||
    (item.schema_version === 2 && meta.engine === "moon-civil-window-v1" && meta.time_certainty === "unknown")
  );
}

function RoleSelection({ role, selection, profiles, snapshots, locale, onChange }: {
  role: keyof Roles;
  selection: Selection;
  profiles: readonly Profile[];
  snapshots: readonly ChartHistoryItem[];
  locale: Locale;
  onChange: (selection: Selection) => void;
}) {
  const id = useId();
  const m = messages[locale];
  const t = createTranslator({ locale, messages: m });
  const date = new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "short", timeZone: "UTC" });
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
      <select id={`${id}-chart`} name={`${role}_snapshot`} value={selection.snapshot_id}
        disabled={snapshots.length === 0}
        aria-describedby={selection.profile_id && !snapshots.length ? `${id}-empty` : undefined}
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
      {selection.profile_id && !snapshots.length && <p id={`${id}-empty`}>{m.noSnapshots}</p>}
    </fieldset>
  );
}

function Comparison({ result, locale }: { result: MilanResult; locale: Locale }) {
  const m = messages[locale];
  const t = createTranslator({ locale, messages: m });
  const format = new Intl.NumberFormat(locale === "ne" ? "ne-NP-u-nu-deva" : "en");
  const total = result.total_half_points;
  const hasTotal = result.certainty !== "unavailable" && total !== null &&
    Number.isInteger(total) && total >= 0 && total <= 72 && result.components.length === 8 &&
    new Set(result.components.map((part) => part.id)).size === 8 &&
    result.components.every((part) => part.status === "established" && part.reason === null &&
      part.half_points !== null && Number.isInteger(part.half_points) &&
      part.half_points >= 0 && part.half_points <= part.max_half_points) &&
    result.components.reduce((sum, part) => sum + (part.half_points ?? 0), 0) === total;
  return (
    <section className="milan-result" aria-label={m.breakdown}>
      <h3>{hasTotal ? t("total", {
        score: format.format(total / 2), maximum: format.format(36),
      }) : m.noTotal}</h3>
      {hasTotal && result.certainty === "conditional" && <p className="milan-conditional">{m.conditional}</p>}
      <p title={result.methodology_revision}>{t("method", { name: result.methodology })}</p>
      <table>
        <caption className="milan-visually-hidden">{m.breakdown}</caption>
        <thead><tr><th scope="col">{m.component}</th><th scope="col">{m.points}</th>
          <th scope="col">{m.maximum}</th></tr></thead>
        <tbody>
          {result.components.map((part) => (
            <tr key={part.id}>
              <th scope="row">{m.kootas[part.id]}</th>
              <td>{part.half_points === null ? <>{m.unavailable}
                {part.reason && <small>{m.reasons[part.reason]}</small>}</> : format.format(part.half_points / 2)}</td>
              <td>{format.format(part.max_half_points / 2)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function BoundWorkspace({ locale, profiles, snapshots, compare }: WorkspaceProps) {
  const title = useId();
  const m = messages[locale];
  const [roles, setRoles] = useState<Roles>({ bride: emptySelection, groom: emptySelection });
  const { state, run, clear, blocked } = useTransitRequest<{ selection: string; result: MilanResult }>();
  const eligible = snapshots.filter(eligibleSnapshot);
  const byRole = (role: keyof Roles) => eligible.filter((item) => item.profile_id === roles[role].profile_id);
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
      <header><h2 id={title}>{m.title}</h2><p>{m.intro}</p><p>{m.framing}</p></header>
      <form onSubmit={(event) => {
        event.preventDefault();
        if (selection) void run(async (signal) => ({ selection, result: await compare(roles, signal) }));
      }}>
        <div className="milan-roles">
          {(["bride", "groom"] as const).map((role) => (
            <RoleSelection key={role} role={role} selection={roles[role]} profiles={profiles}
              snapshots={role === "bride" ? brideCharts : groomCharts} locale={locale} onChange={(next) => {
                clear();
                setRoles((current) => ({ ...current, [role]: next }));
              }} />
          ))}
        </div>
        <div aria-live="polite">
          {repeated && <p>{m.sameProfile}</p>}
          {state.status === "pending" && <p>{m.loading}</p>}
          {state.status === "error" && <p>{errorLabel}</p>}
        </div>
        <button disabled={!selection || blocked || state.status === "pending"}>{m.compare}</button>
      </form>
      <div aria-live="polite">
        {state.status === "ready" && selection === state.value.selection &&
          <Comparison result={state.value.result} locale={locale} />}
      </div>
    </section>
  );
}

/** Mount only within an owner-scoped host after release approval. */
export function MilanWorkspace(props: WorkspaceProps) {
  return <BoundWorkspace key={props.sessionKey} {...props} />;
}
