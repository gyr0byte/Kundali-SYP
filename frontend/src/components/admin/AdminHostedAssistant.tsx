"use client";

import { useEffect, useState } from "react";
import { useAuthSession } from "@/components/auth/AuthSessionProvider";
import { apiRequest } from "@/lib/api/client";
import { createScopedAuthConfig } from "@/lib/api/reviews";
import type { Locale } from "@/lib/kundali/types";

type Status = "unselected" | "approval_required" | "missing_key" | "ready" | "configuration_error" |
  "retired" | "cooldown" | "budget_exhausted";
interface ProviderStatus {
  models: { provider: string; model: string; status: Status }[];
  process_dispatches: number;
  approved_budget_remaining: number;
  outcomes: Record<string, number>;
}
const copy = {
  en: {
    title: "Hosted Assistant demo status", sent: "Requests this session",
    remaining: "Approved requests remaining", accepted: "Validated model responses",
    other: "Failed or cancelled dispatches", unavailable: "Provider status is unavailable. Refresh to try again.",
    states: {
      unselected: "Outside configured order", approval_required: "Approval required",
      missing_key: "Local key unavailable", ready: "Configured", retired: "Model unavailable",
      configuration_error: "Provider rejected configuration",
      cooldown: "Cooling down", budget_exhausted: "Budget used",
    },
  },
  ne: {
    title: "होस्टेड सहायकको प्रदर्शन अवस्था", sent: "यस सत्रमा पठाइएका अनुरोध",
    remaining: "बाँकी स्वीकृत अनुरोध", accepted: "जाँचमा मान्य मोडेल उत्तर",
    other: "असफल वा रद्द भएका अनुरोध", unavailable: "प्रदायकको अवस्था उपलब्ध छैन। फेरि लोड गर्नुहोस्।",
    states: {
      unselected: "कन्फिगर गरिएको क्रममा छैन", approval_required: "स्वीकृति आवश्यक",
      missing_key: "स्थानीय कुञ्जी उपलब्ध छैन", ready: "कन्फिगर गरिएको", retired: "मोडेल उपलब्ध छैन",
      configuration_error: "प्रदायकले कन्फिगरेसन अस्वीकार गर्‍यो",
      cooldown: "पर्खाइमा", budget_exhausted: "अनुरोध सीमा सकियो",
    },
  },
};

export function AdminHostedAssistant({ actorId, locale, refresh }: {
  actorId: string; locale: Locale; refresh: number;
}) {
  const auth = useAuthSession();
  const t = copy[locale];
  const [result, setResult] = useState<{ refresh: number; data: ProviderStatus | null } | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    const config = createScopedAuthConfig(auth, actorId, signal);
    const active = () => !signal.aborted && auth.getSnapshot().user?.id === actorId &&
      auth.getSnapshot().user?.role === "admin";
    void apiRequest<ProviderStatus>("/admin/assistant-academic", { config, signal }).then(
      (data) => { if (active()) setResult({ refresh, data }); },
      () => { if (active()) setResult({ refresh, data: null }); },
    );
    return () => controller.abort();
  }, [actorId, auth, refresh]);
  const current = result?.refresh === refresh ? result : null;
  if (!current) return null;
  const { data } = current;
  if (!data) return <p role="status" className="quality-note">{t.unavailable}</p>;
  const count = new Intl.NumberFormat(locale);
  const accepted = data.outcomes.accepted ?? 0;
  const failed = Object.values(data.outcomes).reduce((total, value) => total + value, 0) - accepted;
  return <section className="quality-note grid gap-2" aria-labelledby="hosted-provider-status">
    <h2 id="hosted-provider-status" className="font-semibold">{t.title}</h2>
    <dl className="grid gap-1 sm:grid-cols-2">
      {data.models.map((model) => <div key={model.model}>
        <dt className="wrap-anywhere" lang="en">{model.model}</dt>
        <dd>{t.states[model.status]}</dd>
      </div>)}
    </dl>
    <dl className="grid gap-1 sm:grid-cols-2">
      <div><dt>{t.sent}</dt><dd>{count.format(data.process_dispatches)}</dd></div>
      <div><dt>{t.remaining}</dt><dd>{count.format(data.approved_budget_remaining)}</dd></div>
      <div><dt>{t.accepted}</dt><dd>{count.format(accepted)}</dd></div>
      <div><dt>{t.other}</dt><dd>{count.format(failed)}</dd></div>
    </dl>
  </section>;
}
