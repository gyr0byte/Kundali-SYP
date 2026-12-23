export function shiftMonth(value: string, delta: number) {
  const [year, month] = value.split("-").map(Number);
  return new Date(Date.UTC(year, month - 1 + delta, 1)).toISOString().slice(0, 10);
}

export function todayIn(timezone: string, clock = new Date()) {
  try {
    return new Intl.DateTimeFormat("sv-SE", { timeZone: timezone }).format(clock);
  } catch { return ""; }
}

export function normalizeJump(text: string) {
  return text.trim().replace(/[०-९]/g, d => String(d.charCodeAt(0) - 2406));
}

export function focusIndex(key: string, index: number, size: number, offset: number) {
  const column = (index + offset) % 7;
  const deltas: Record<string, number> = {
    ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7, Home: -column, End: 6 - column,
  };
  return Object.hasOwn(deltas, key) ? Math.max(0, Math.min(size - 1, index + deltas[key])) : null;
}

// Resolve the local wall time against both offsets around a daylight-saving change.
// Reject gaps and ambiguous folds instead of silently choosing a different instant.
export function instant(value:string, timeZone:string) {
  const wall = Date.parse(value+"Z");
  if (!Number.isFinite(wall)) return null;
  const fmt = new Intl.DateTimeFormat("en-GB",{timeZone,hour:"2-digit",minute:"2-digit",hourCycle:"h23"});
  const local = (date:Date) => todayIn(timeZone,date)+"T"+fmt.format(date);
  const matches = new Set<number>();
  for (const shift of [-86400000,86400000]) {
    const probe = new Date(wall+shift);
    const candidate = new Date(wall+probe.getTime()-Date.parse(local(probe)+"Z"));
    if (local(candidate)===value) matches.add(candidate.getTime());
  }
  return matches.size===1 ? new Date([...matches][0]).toISOString() : null;
}
