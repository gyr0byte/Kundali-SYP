"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { useOptionalAuthSession } from "@/components/auth/AuthSessionProvider";
import { apiRequest } from "@/lib/api/client";
import { createScopedAuthConfig } from "@/lib/api/reviews";
import { formatReviewNumber, formatReviewTimestamp } from "@/lib/reviews/format";
import type { Locale } from "@/lib/kundali/types";
import { Billing } from "./Billing";
import { billingCopy } from "./billing-copy";
import "./membership.css";

const copy = {
  en: {
    title: "Membership", intro: "Compare plans and try a change without paying.",
    demo: "Demo prices in NPR. No payment is collected.", current: "Current plan",
    free: "Free", plus: "Plus", professional: "Professional", planned: "Planned · unavailable",
    month: "per month", includes: "Everything in Free, plus", locked: "Plus features are locked on Free.",
    academic: "Supervised academic access includes all existing tools. Plan changes are disabled.",
    active: "Active", expired: "Plus expired", cancelled: "Plus cancelled", pending: "Pending",
    always: "No expiry", end: "Plus access", cancel: "Cancel Plus and return to Free", try: "Try Plus for 30 days",
    adminTerms: "Revoking Plus returns this account to Free immediately. Saved records and permissions stay unchanged.",
    terms: "Plus ends automatically. Cancelling returns you to Free immediately. Your saved records stay available.",
    confirm: "Confirm change", back: "Go back", account: "Account ID", lookup: "Look up account",
    days: "Days of access", grant: "Grant demo Plus", revoke: "Revoke Plus now", log: "Recent changes",
    upgrade: "Upgraded", revokeEvent: "Revoked", grantEvent: "Granted", cancelEvent: "Cancelled",
    actor: "Changed by", empty: "No changes yet.", retry: "Refresh", loading: "Checking access…",
    error: "Could not verify membership. Check the account and refresh before trying again.",
    saved: "Membership updated.", inventory: "Plan comparison", admin: "Selected account",
    restricted: "Plan changes are available only in the synthetic demo.", need: "Requires Plus. See Membership for details.",
    features: { natal: "Birth chart", dasha: "Dasha timeline", d9_d10: "D9 and D10", exports: "Basic chart exports", milan: "Basic Milan", daily: "Daily Panchang", assistant: "Grounded Assistant", alerts: "Transit notifications", reports: "Kundali and Milan PDF reports", calendar: "Interactive monthly calendar", divisions: "D2, D3, D7 and D12", formations: "Expanded Yogas and Manglik check", context: "Contextual Assistant" },
  },
  ne: {
    title: "सदस्यता", intro: "योजनाहरू तुलना गर्नुहोस् र पैसा नतिरी योजना परिवर्तन गरेर हेर्नुहोस्।",
    demo: "नमुनाका लागि मूल्य नेपाली रुपैयाँमा छ। पैसा लिइँदैन।", current: "हालको योजना",
    free: "निःशुल्क", plus: "प्लस", professional: "व्यावसायिक", planned: "प्रस्तावित · अहिले उपलब्ध छैन",
    month: "प्रति महिना", includes: "निःशुल्क योजनाका सबै सुविधासहित", locked: "निःशुल्क योजनामा प्लसका सुविधा उपलब्ध छैनन्।",
    academic: "सुपरिवेक्षणमा हुने शैक्षिक प्रदर्शनमा हालका सबै सुविधा खुला छन्। योजना परिवर्तन गर्न मिल्दैन।",
    active: "सक्रिय", expired: "प्लसको अवधि सकियो", cancelled: "प्लस रद्द भयो", pending: "प्रतीक्षामा",
    always: "समयसीमा छैन", end: "प्लसको अवधि", cancel: "प्लस रद्द गरी निःशुल्क योजनामा फर्कनुहोस्", try: "३० दिनका लागि प्लस चलाएर हेर्नुहोस्",
    adminTerms: "प्लस हटाएपछि यो खातामा निःशुल्क योजना तुरुन्तै लागू हुन्छ। सुरक्षित अभिलेख र अनुमतिहरू यथावत् रहन्छन्।",
    terms: "अवधि सकिएपछि प्लस स्वतः बन्द हुन्छ। रद्द गरेमा निःशुल्क योजना तुरुन्तै लागू हुन्छ। सुरक्षित अभिलेखहरू उपलब्ध रहन्छन्।",
    confirm: "परिवर्तन पुष्टि गर्नुहोस्", back: "फर्कनुहोस्", account: "खाता आईडी", lookup: "खाता खोज्नुहोस्",
    days: "अवधि (दिन)", grant: "नमुना प्लस दिनुहोस्", revoke: "प्लस अहिले हटाउनुहोस्", log: "हालका परिवर्तनहरू",
    upgrade: "प्लसमा परिवर्तन", revokeEvent: "हटाइयो", grantEvent: "दिइयो", cancelEvent: "रद्द गरियो",
    actor: "परिवर्तन गर्ने", empty: "अहिलेसम्म कुनै परिवर्तन छैन।", retry: "फेरि हेर्नुहोस्", loading: "सुविधा जाँचिँदै छ…",
    error: "सदस्यता जाँच्न सकिएन। खाता जाँचेर फेरि हेर्नुहोस्।", saved: "सदस्यता अद्यावधिक भयो।",
    inventory: "योजनाको तुलना", admin: "छानिएको खाता", restricted: "नमुना परीक्षणमा मात्र योजना परिवर्तन गर्न मिल्छ।",
    need: "प्लस चाहिन्छ। विवरणका लागि सदस्यता हेर्नुहोस्।",
    features: { natal: "जन्मकुण्डली", dasha: "दशाक्रम", d9_d10: "D9 र D10", exports: "सामान्य चार्ट निर्यात", milan: "आधारभूत मिलान", daily: "दैनिक पञ्चाङ्ग", assistant: "प्रमाणमा आधारित सहायक", alerts: "गोचर सूचना", reports: "कुण्डली र मिलानका PDF प्रतिवेदन", calendar: "अन्तरक्रियात्मक मासिक पात्रो", divisions: "D2, D3, D7 र D12", formations: "थप योग र माङ्गलिक जाँच", context: "सन्दर्भअनुसारको सहायक" },
  },
};
export const membershipCopy = copy;
type Feature = keyof typeof copy.en.features;
type Plan = { plan: "free" | "plus" | "professional"; npr: number; planned: boolean; features: Feature[] };
type Summary = {
  account: string; revision: string | null; mode: "academic" | "synthetic" | "standard";
  billing: boolean; purchased: boolean; mutable: boolean; plan: "free" | "plus"; version: number; plans: Plan[];
  status: "active" | "expired" | "cancelled" | "free" | "pending"; start: string | null; end: string | null;
  events?: { action: "grant" | "upgrade" | "revoke" | "cancel"; at: string; actor: string | null; days: number | null }[];
};

export const PlusAccess = createContext(false);
export function PlusNote({ locale, feature }: { locale: Locale; feature: Feature }) {
  const t = copy[locale];
  return <p className="membership-note"><strong>{t.features[feature]}</strong> · {t.need}</p>;
}

export function useMembership(owner?: string, baseUrl?: string) {
  const session = useOptionalAuthSession();
  const [data, setData] = useState<Summary>();
  const [state, setState] = useState<"loading" | "error" | "ready" | "saved">("loading");
  const pending = useRef<AbortController | null>(null);
  const load = useCallback((account?: string, body?: object) => {
    if (!owner || !session) return;
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    const { signal } = controller;
    return apiRequest<Summary>(account ? "/admin/subscriptions/" + encodeURIComponent(account) : "/subscription", {
      config: createScopedAuthConfig(session, owner, signal, { baseUrl }), signal, method: body ? "POST" : "GET", body,
    }).then(result => {
      if (result.account !== (account ?? owner)) throw new Error("Account changed");
      if (!signal.aborted) { setData(result); setState(body ? "saved" : "ready"); }
    }).catch(() => {
      if (!signal.aborted) { setData(undefined); setState("error"); }
    });
  }, [owner, session, baseUrl]);
  useEffect(() => {
    void load();
    return () => pending.current?.abort();
  }, [load]);
  function request(account?: string, body?: object) {
    setState("loading");
    return load(account, body);
  }
  const own = data && data.account === owner && !data.events ? data : undefined;
  useEffect(() => {
    if (!own || own.mode !== "synthetic") return;
    const refresh = () => { if (state !== "loading") void load(); };
    window.addEventListener("focus", refresh);
    const timer = window.setTimeout(refresh, Math.min(60000, own.plan === "plus" && own.end ? Math.max(1000, Date.parse(own.end) - Date.now()) : 60000));
    return () => { window.removeEventListener("focus", refresh); clearTimeout(timer); };
  }, [own, load, state]);
  const refresh = useCallback(() => { void load(); }, [load]);
  return { data: data?.events ? data : own, state, request, refresh, plus: own?.mode === "academic" || own?.plan === "plus" };
}

export function Membership({ locale, membership, admin = false }: {
  locale: Locale; membership: ReturnType<typeof useMembership>; admin?: boolean;
}) {
  const { data, state, request } = membership;
  const t = copy[locale];
  const [account, setAccount] = useState("");
  const [days, setDays] = useState("7");
  const [confirmation, setConfirmation] = useState<string>();
  const changeKey = JSON.stringify([data?.account, data?.revision, days]);
  const confirm = confirmation === changeKey;
  const number = (value: number) => formatReviewNumber(value, locale);
  const date = (iso: string) => formatReviewTimestamp(iso, locale, "—");
  const loading = state === "loading";
  const selected = data && (!admin || (data.events && data.account === account));
  const active = data?.plan === "plus";
  const action = admin ? active ? t.revoke : t.grant : active ? t.cancel : t.try;
  const eventNames = { upgrade: t.upgrade, cancel: t.cancelEvent, grant: t.grantEvent, revoke: t.revokeEvent };
  return <div className="membership">
    {admin && <form onSubmit={e => { e.preventDefault(); setConfirmation(undefined); void request(account); }}>
      <label htmlFor="member-id">{t.account}
        <input required id="member-id" name="account" autoComplete="off" value={account} pattern="[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
          onChange={e => { setAccount(e.target.value.trim().toLowerCase()); setConfirmation(undefined); }} />
      </label>
      <button disabled={loading}>{t.lookup}</button>
    </form>}
    <p role="status" hidden={state === "ready"}>{loading ? t.loading : state === "error" ? t.error : state === "saved" && selected ? t.saved : ""}</p>
    {state === "error" && <button onClick={() => void request()}>{t.retry}</button>}
    {selected && data && <section className="member-current">
      <div><h2>{admin ? t.admin : t.current}</h2>
        <p className="member-name">{t[data.plan]} · {data.status === "free" ? t.always : t[data.status]}</p>
        {data.start && data.end && <p>{t.end} · {date(data.start)} – {date(data.end)}</p>}
        <p>{t.account} · <bdi>{data.account}</bdi></p>
      </div>
      {data.mode === "academic" ? <p>{t.academic}</p> : data.billing && (!admin || (active && data.purchased)) ? <p>{billingCopy[locale].demo}</p> : <div>
        <p>{!active && t.locked} {data.mutable ? admin ? t.adminTerms : t.terms : t.restricted}</p>
        {data.mutable && <form onSubmit={e => {
          e.preventDefault();
          if (!confirm && (active || admin)) { setConfirmation(changeKey); return; }
          setConfirmation(undefined);
          void request(admin ? account : undefined, { revision: data.revision,
            ...admin ? { days: active ? null : Number(days) } : { plan: active ? "free" : "plus" } });
        }}>
          {admin && !active && <label htmlFor="grant-days">{t.days}
            <input id="grant-days" name="days" required type="number" min="1" max="30" value={days} disabled={confirm} onChange={e => setDays(e.target.value)} />
          </label>}
          {confirm && <strong>{action}</strong>}
          <button disabled={loading}>{confirm ? t.confirm : action}</button>
          {confirm && <button type="button" onClick={() => setConfirmation(undefined)}>{t.back}</button>}
        </form>}
      </div>}
    </section>}
    {!admin && data?.billing && <Billing owner={data.account} locale={locale} active={active} paid={data.purchased}
      price={data.plans.find(p => p.plan === "plus")?.npr} refresh={membership.refresh} />}
    {selected && data?.events && <section className="member-audit"><h2>{t.log}</h2>
      {!data.events.length && <p>{t.empty}</p>}
      {data.events.map((event,i) => <p key={i}><strong>{eventNames[event.action]}</strong> · {date(event.at)}
        {event.days && <> · {t.days} {number(event.days)}</>} · {t.actor} {event.actor ?? "—"}</p>)}
    </section>}
    {data && <section><h2>{t.inventory} · v{number(data.version)}</h2>
      <p>{t.demo}</p>
      <div className="member-plans">{data.plans.map(plan => <article key={plan.plan} data-plan={plan.plan}>
        <h3>{t[plan.plan]}</h3>
        <p><strong>{locale === "ne" ? "रु." : "NPR"} {number(plan.npr)}</strong> {plan.plan === "plus" ? "/ " + billingCopy[locale].duration : t.month}</p>
        {plan.planned && <p>{t.planned}</p>}
        {plan.plan === "plus" && <p>{t.includes}</p>}
        {!plan.planned && <ul>{plan.features.filter(f => plan.plan === "free" || !data.plans[0].features.includes(f)).map(f => <li key={f}>{t.features[f]}</li>)}</ul>}
      </article>)}</div>
    </section>}
  </div>;
}

export function AdminMembership({ locale, owner }: { locale: Locale; owner: string }) {
  const membership = useMembership(owner);
  return <Membership locale={locale} membership={membership} admin />;
}

export function usePlusAccess() { return useContext(PlusAccess); }
