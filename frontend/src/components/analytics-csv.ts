import type { Business } from "./analytics-data";
export const series = ["registrations","attempts","verified","gross_paisa","new_periods","renewals","requests"] as const;

// Only fixed column names, validated calendar dates and nonnegative integers leave the app.
export function dailyCsv(data:Business) {
  if(!data.window.synthetic || data.daily.length>90) throw new Error("Invalid period");
  const rows = data.daily.map(row => {
    const values=series.map(key=>row[key]);
    if(typeof row.day!=="string" || !/^\d{4}-\d{2}-\d{2}$/.test(row.day) || values.some(v=>v===undefined || !Number.isSafeInteger(v) || v<0))
      throw new Error("Invalid aggregate");
    return [row.day,...values].join(",");
  });

  return ["synthetic_day_asia_kathmandu,"+series.join(","),...rows].join("\r\n")+"\r\n";
}
