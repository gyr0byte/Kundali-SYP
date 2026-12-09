"use client";

import { useEffect, useState } from "react";
import { apiRequest, type ApiClientConfig } from "@/lib/api/client";
import type { ChartDignity } from "@/lib/kundali/types";

export type DignityView = { phase: "loading" | "error" } | { phase: "ready"; value: ChartDignity };

export function useSnapshotDignity(id: string | null, config: ApiClientConfig): DignityView | undefined {
  const [state, setState] = useState<{ id: string; config: ApiClientConfig; view: DignityView }>();
  useEffect(() => {
    if (!id) return;
    const request = new AbortController();
    const save = (view: DignityView) => {
      if (!request.signal.aborted) setState({ id, config, view });
    };
    void apiRequest<ChartDignity>(`/charts/${encodeURIComponent(id)}/dignity`, {
      config, signal: request.signal,
    }).then(value => {
      if (value?.snapshot_id !== id || value.rule_set !== "parashara-ch3-v1" || !Array.isArray(value.placements)) {
        save({ phase: "error" });
      } else {
        save({ phase: "ready", value });
      }
    }, () => save({ phase: "error" }));
    return () => request.abort();
  }, [config, id]);
  return !id ? undefined : state?.id === id && state.config === config ? state.view : { phase: "loading" };
}
