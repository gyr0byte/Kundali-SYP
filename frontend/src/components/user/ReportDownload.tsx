"use client";

import { apiRequest } from "@/lib/api/client";
import { createScopedAuthConfig } from "@/lib/api/reviews";
import { useOptionalAuthSession } from "../auth/AuthSessionProvider";
import { PlusNote, usePlusAccess } from "../Membership";

import { useLayoutEffect, useRef, useState } from "react";
import { reportMessages } from "@/lib/reports/paper";
import type { Locale } from "@/lib/kundali/types";

export function ReportDownload({ kind, locale, windowOnly = false, generate }: {
  kind: "kundali" | "milan";
  locale: Locale;
  windowOnly?: boolean;
  generate: (signal: AbortSignal) => Promise<Blob>;
}) {
  const t = reportMessages[locale];
  const active = useRef<AbortController | null>(null);
  const [status, setStatus] = useState<"idle" | "preparing" | "done" | "failed">("idle");
  useLayoutEffect(() => () => active.current?.abort(), []);

  const session = useOptionalAuthSession();
  const owner = session?.user?.id;
  const plus = usePlusAccess();
  if (!plus) return <PlusNote locale={locale} feature="reports" />;

  async function download() {
    if (!session || !owner) return;
    if (active.current) return;
    const controller = new AbortController();
    active.current = controller;
    setStatus("preparing");
    try {
      const config = createScopedAuthConfig(session, owner, controller.signal);
      await apiRequest("/subscription/reports", { config, signal: controller.signal });
      const file = await generate(controller.signal);
      controller.signal.throwIfAborted();
      await apiRequest("/subscription/reports", { config, signal: controller.signal });
      controller.signal.throwIfAborted();
      const link = document.createElement("a");
      const url = URL.createObjectURL(file);
      try {
        link.href = url;
        link.download = `${kind}-report-${locale}.pdf`;
        document.body.append(link);
        link.click();
        setStatus("done");
      } finally {
        link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 5000);
      }
    } catch {
      if (!controller.signal.aborted) setStatus("failed");
    } finally {
      active.current = null;
    }
  }

  return <section data-heritage-surface="light" aria-label={t[kind]} data-report={kind}
    className="flex min-w-0 flex-wrap items-center gap-3 rounded border border-[var(--heritage-line)] bg-[var(--heritage-surface)] p-4 text-[var(--heritage-text)]">
    <div className="min-w-0 flex-1 basis-64">
      <h3 className="font-semibold">{windowOnly ? t.partial : t[kind]}</h3>
      <p className="text-sm leading-relaxed text-[var(--heritage-text-muted)]">
        {windowOnly ? t.windowHint : kind === "kundali" ? t.kundaliHint : t.milanHint}
      </p>
    </div>
    <button type="button" disabled={status === "preparing"} onClick={() => void download()}
      className="min-h-11 max-w-full rounded bg-[var(--heritage-action)] px-4 py-2 font-semibold text-[var(--heritage-action-text)] hover:bg-[var(--heritage-action-hover)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--heritage-focus)] disabled:opacity-70">
      {t.download}
    </button>
    {status !== "idle" && <p role={status === "failed" ? "alert" : "status"}
      className="basis-full text-sm">{t[status]}</p>}
  </section>;
}
