import { useEffect, useEffectEvent, useRef, useState } from "react";
import { ApiClientError } from "@/lib/api/client";

type Answer<T> = { key: string; data: T } | { key: string; error: unknown };

// Only this mounted owner workspace can reuse a result. Never persist coordinates.
export function useCalendarQuery<T>(key: string | null, load: (signal: AbortSignal) => Promise<T>) {
  const cache = useRef(new Map<string, { expires: number; data: T }>());
  const [answer, setAnswer] = useState<Answer<T>>();
  const [attempt, setAttempt] = useState(0);
  const request = useEffectEvent(load);
  useEffect(() => {
    if (!key) return;
    const controller = new AbortController();
    const { signal } = controller;
    const entries = cache.current;
    let retried = false;
    async function fetchValue(id: string) {
      const hit = entries.get(id);
      try {
        const data = hit && hit.expires > Date.now() ? hit.data : await request(signal);
        if (signal.aborted) return;
        if (data !== hit?.data) {
          if (entries.size >= 6) entries.delete(entries.keys().next().value!);
          entries.set(id, { data, expires: Date.now() + 120_000 });
        }
        setAnswer({ key: id, data });
      } catch (error) {
        if (signal.aborted) return;
        if (!retried && error instanceof ApiClientError && error.status === 503 && error.responseCode === "busy") {
          retried = true;
          timer = setTimeout(() => void fetchValue(id), (error.retryAfterSeconds ?? 1) * 1000);
        } else setAnswer({ key: id, error });
      }
    }
    let timer = setTimeout(() => void fetchValue(key), entries.has(key) ? 0 : 240);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [key, attempt]);
  const current = answer?.key === key ? answer : undefined;
  return {
    data: current && "data" in current ? current.data : undefined,
    error: current && "error" in current ? current.error : undefined,
    retry: () => {
      if (key) cache.current.delete(key);
      setAnswer(undefined);
      setAttempt(n => n + 1);
    },
  };
}
