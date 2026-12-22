import { apiRequest, type ApiClientConfig } from "./client.ts";
import type { PanchangDay, PanchangInput } from "./panchang";
import { transitBodies, alertEventTypes, type TransitBody, type AlertEventType } from "./transits.ts";

export type LocalEvent = {
  body: TransitBody;
  event_type: AlertEventType;
  direction: "direct" | "retrograde";
  at_utc: string;
  local: string;
  from_sign: number;
  to_sign: number;
  source: "swieph" | "moshier";
};
export type Month = { days: PanchangDay[]; events: LocalEvent[] | null; timezone: string };

export function readMonth(config: ApiClientConfig, body: Pick<PanchangInput, "calendar" | "date" | "timezone">, signal: AbortSignal) {
  return apiRequest<Month>("/panchang/month", {
    config, method: "POST", body, signal, readSuccess: async response => {
      const month: Month = await response.json();
      const key = body.calendar === "AD" ? "ad" : "bs";
      if (month.timezone !== body.timezone || month.days[0]?.[key] !== body.date ||
          month.days.length < 28 || month.days.length > 32 ||
          month.days.some((day, i) => day[key] !== body.date.slice(0, 8) + String(i + 1).padStart(2, "0") ||
            Date.parse(day.ad) !== Date.parse(month.days[0].ad) + i * 86400000) ||
          (month.events !== null && (!Array.isArray(month.events) || month.events.some(e =>
            !transitBodies.includes(e.body) || !alertEventTypes.includes(e.event_type) ||
            !["direct", "retrograde"].includes(e.direction) || !["swieph", "moshier"].includes(e.source) ||
            ![e.from_sign, e.to_sign].every(sign => Number.isInteger(sign) && sign >= 0 && sign < 12) ||
            !Number.isFinite(Date.parse(e.at_utc)) || !month.days.some(d => d.ad === e.local.slice(0, 10)))))) {
        throw new Error("Calendar response mismatch");
      }
      return month;
    },
  });
}
