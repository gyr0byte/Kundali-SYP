"use client";

import { readFormations } from "@/lib/api/yogas";

import { useCallback, useEffect, useState } from "react";
import type { AuthSessionContextValue } from "@/components/auth/AuthSessionProvider";
import { listChartHistory } from "@/lib/api/charts";
import { resolveApiBaseUrl } from "@/lib/api/client";
import { compareMilan, readMilanAvailability, type MilanRoles } from "@/lib/api/milan";
import { createScopedAuthConfig } from "@/lib/api/reviews";
import type { BirthProfile, ChartHistoryItem, Locale } from "@/lib/kundali/types";
import { MilanWorkspace } from "./MilanWorkspace";

type Session = Pick<AuthSessionContextValue, "getSnapshot" | "getAccessToken" | "onUnauthorizedRefresh">;

function isLoopback(url: URL) {
  return ["http:", "https:"].includes(url.protocol) &&
    ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname);
}

export function useMilanDemo(session: Session | null, ownerId: string | undefined, apiBaseUrl?: string) {
  const { getSnapshot, getAccessToken, onUnauthorizedRefresh } = session ?? {};
  const [checked, setChecked] = useState<{ scope: string; enabled: boolean }>();
  const scope = ownerId ? JSON.stringify([ownerId, apiBaseUrl]) : null;
  useEffect(() => {
    if (!scope || !ownerId || !getSnapshot || !getAccessToken || !onUnauthorizedRefresh) return;
    const request = new AbortController();
    const check = async () => {
      try {
        if (!isLoopback(new URL(window.location.origin)) || !isLoopback(new URL(resolveApiBaseUrl(apiBaseUrl)))) return false;
        return await readMilanAvailability(createScopedAuthConfig(
          { getSnapshot, getAccessToken, onUnauthorizedRefresh },
          ownerId, request.signal, { baseUrl: apiBaseUrl },
        ), request.signal);
      } catch {
        return false;
      }
    };
    void check().then((enabled) => {
      if (!request.signal.aborted) setChecked({ scope, enabled });
    });
    return () => request.abort();
  }, [scope, ownerId, apiBaseUrl, getSnapshot, getAccessToken, onUnauthorizedRefresh]);
  if (!scope) return "disabled";
  if (checked?.scope !== scope) return "checking";
  return checked.enabled ? "enabled" : "disabled";
}

export function MilanPanel({ session, ownerId, profiles, loadingProfiles, locale, apiBaseUrl }: {
  session: Session;
  ownerId: string;
  profiles: readonly BirthProfile[];
  loadingProfiles: boolean;
  locale: Locale;
  apiBaseUrl?: string;
}) {
  const { getSnapshot, getAccessToken, onUnauthorizedRefresh } = session;
  const config = useCallback((signal: AbortSignal) => createScopedAuthConfig(
    { getSnapshot, getAccessToken, onUnauthorizedRefresh }, ownerId, signal,
    { baseUrl: apiBaseUrl, fetchImpl: (input, init) => fetch(input, { ...init, redirect: "error" }) },
  ), [getSnapshot, getAccessToken, onUnauthorizedRefresh, ownerId, apiBaseUrl]);
  const loadSnapshots = useCallback(async (profileId: string, signal: AbortSignal) => {
    const items: ChartHistoryItem[] = [];
    let offset: number | null = 0;
    while (offset !== null) {
      const page = await listChartHistory(config(signal), profileId, offset, signal);
      items.push(...page.items.filter((item) => item.profile_id === profileId && item.is_current_profile_revision));
      if (page.next_offset !== null && page.next_offset <= offset) throw new Error("Invalid history page");
      offset = page.next_offset;
    }
    return items;
  }, [config]);
  const compare = (roles: MilanRoles, signal: AbortSignal) => {
    const client = config(signal);
    const placement = async (id: string) => {
      const { manglik, time_certainty } = await readFormations(client, id, signal);
      return { manglik, time_certainty };
    };
    // Keep the ordered pair authorization and current revision check last.
    return Promise.all([placement(roles.bride.snapshot_id), placement(roles.groom.snapshot_id)])
      .then(async ([bride, groom]) => ({
        ...await compareMilan(client, roles, signal), placements: { bride, groom },
      }));
  };
  return <MilanWorkspace sessionKey={ownerId} locale={locale} loadingProfiles={loadingProfiles} withinWorkspacePage
    profiles={profiles.filter((profile) => profile.owner_id === ownerId && !profile.is_synthetic_sample)}
    loadSnapshots={loadSnapshots} compare={compare} />;
}
