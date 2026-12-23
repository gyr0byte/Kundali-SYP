"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useAuthSession } from "./auth/AuthSessionProvider";
import { apiRequest } from "@/lib/api/client";
import { createScopedAuthConfig } from "@/lib/api/reviews";
import { formatReviewTimestamp } from "@/lib/reviews/format";
import type { Locale } from "@/lib/kundali/types";
import { billingCopy } from "./billing-copy";
import "./membership.css";

const states = ["initiated", "pending", "delivered", "failed", "cancelled", "expired", "review", "refunded"] as const;
const methods = ["mock", "esewa", "khalti"] as const;
const outcomes = ["completed", "pending", "failed", "cancelled", "expired", "refunded"] as const;
type Method = typeof methods[number];
type State = typeof states[number];
type Review = "grant" | "late" | "inactive" | "duplicate" | "initiation" | "refund_requested" | "refund";
type Offer = {code:string; original:number; discount:number; payable:number; revision:string; policy:number};
type Order = {
  original?:number; discount?:number; code?:string;
  id: string; provider: Method; state: State; amount: number; created: string; expires: string; version: number;
  receipt: string | null; start: string | null; end: string | null; verified: string | null; review: Review | null;
  account?: string; reference?: string; transaction?: string;
  events?: { kind: State | "verified" | "unconfirmed" | "refund_requested"; at: string }[];
};
type History = { orders: Order[]; providers?: Method[]; total?: number; more: boolean };
type Checkout = { order: Order; checkout: { reference: string; url: string; fields: Record<string,string> } | null };
type Props = { owner: string; locale: Locale; admin?: boolean; active?: boolean; paid?: boolean; price?: number; refresh?: () => void };

function redirect({ order, checkout }: Checkout) {
  if (!checkout) return;
  if (order.provider === "khalti" && /^[A-Za-z0-9_-]+$/.test(checkout.reference) &&
      checkout.url === "https://test-pay.khalti.com/?pidx=" + checkout.reference) {
    location.assign(checkout.url);
    return;
  }
  if (order.provider !== "esewa" || checkout.url !== "https://rc-epay.esewa.com.np/api/epay/main/v2/form") throw new Error();
  const form = document.createElement("form");
  form.method = "post";
  form.action = checkout.url;
  for (const [name, value] of Object.entries(checkout.fields)) {
    const field = document.createElement("input");
    Object.assign(field, { type: "hidden", name, value });
    form.append(field);
  }
  document.body.append(form);
  form.submit();
  form.remove();
}

export function Billing({ owner, locale, admin = false, active, paid, price, refresh }: Props) {
  const t = billingCopy[locale];
  const session = useAuthSession();
  const [history, setHistory] = useState<History>();
  const [detail, setDetail] = useState<Order>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const [provider, setProvider] = useState<Method>("mock");
  const [scenario, setScenario] = useState("completed");
  const [code,setCode] = useState("");
  const [offer,setOffer] = useState<Offer>();
  const ne=locale==="ne";
  const [confirm, setConfirm] = useState("");
  const [offset, setOffset] = useState(0);
  const [filter, setFilter] = useState({ provider: "", state: "" });
  const request = useRef<AbortController | null>(null);
  const path = admin ? "/admin/billing" : "/billing";
  const label = (method: Method) => method === "mock" ? t.mock : method === "esewa" ? "eSewa" : "Khalti";
  const money = (amount: number) => (locale === "ne" ? "रु. " : "NPR ") + (amount/100).toLocaleString(ne?"ne-NP":"en-US",{minimumFractionDigits:2,maximumFractionDigits:2});
  const date = (iso: string | null) => formatReviewTimestamp(iso, locale, "—");
  const review = (reason: Order["review"]) => !reason ? t.clear : reason === "grant" ? t.overlap : reason === "refund" ? t.refunded : t[reason];
  const action = active ? t.renew : t.upgrade;
  const breakdown = (o:Partial<Offer>, amount:number) => o.code && o.original && o.discount ?
    o.code+" · "+money(o.original)+" − "+money(o.discount)+" = "+money(amount) : "";
  const key = [provider, scenario, price, active, code, offer?.revision, offer?.payable].join("-");
  const run = useCallback(async (task: "quote" | "list" | "start" | "verify" | "detail" | "refund-review", id = "", body?: object) => {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    const { signal } = controller;
    const config = createScopedAuthConfig(session, owner, signal, { fetchImpl: (url, init) => fetch(url, { ...init, redirect: "error" }) });
    const post = <T,>(url: string, payload?: object) => apiRequest<T>(url, { method: "POST", config, signal, body: payload });
    setBusy(true);
    setError(false);
    setConfirm("");
    try {
      let result: Order | undefined;
      if (task === "quote") {
        const preview = await post<Offer>("/growth/quote",body);
        if (!signal.aborted) setOffer(preview);
        return;
      }
      if (task === "start") {
        const answer = await post<Checkout>(path, body);
        result = answer.order;
        if (!signal.aborted) {setCode("");setOffer(undefined);}
        if (result.provider === "mock") result = await post<Order>(path + "/" + result.id + "/verify", {});
        else redirect(answer);
      }
      if (task === "verify" || task === "refund-review") {
        result = await post<Order>(path + "/" + id + "/" + (admin && task === "verify" ? "check" : task), body);
      }
      if (admin && task !== "list") result = await apiRequest<Order>(path + "/" + id, { config, signal });
      if (result && !signal.aborted) { setDetail(result); refresh?.(); }
      const query = new URLSearchParams({ offset: String(offset) });
      if (filter.provider) query.set("provider", filter.provider);
      if (filter.state) query.set("state", filter.state);
      const items = await apiRequest<History>(path + "?" + query, { config, signal });
      if (!signal.aborted) setHistory(items);
    } catch {
      if (!signal.aborted) { setError(true); setDetail(undefined); setOffer(undefined); }
    } finally {
      if (!signal.aborted) setBusy(false);
    }
  }, [admin, filter, offset, owner, path, refresh, session]);

  useEffect(() => {
    const timer = setTimeout(() => {
      const params = new URLSearchParams(location.search);
      const id = params.get("billing");
      if (!admin && id && /^[a-f0-9-]{36}$/.test(id)) {
        window.history.replaceState(window.history.state, "", "/user");
        void run("verify", id, { data: params.get("data")?.replaceAll(" ", "+"), pidx: params.get("pidx") });
      } else void run("list");
    }, 0);
    return () => { clearTimeout(timer); request.current?.abort(); };
  }, [run, admin]);

  function download(order: Order) {
    const lines = [t.document, order.receipt, t.order + " · " + order.id, label(order.provider), date(order.verified),
      "Plus v" + order.version + " · " + money(order.amount), t.period + " · " + date(order.start) + " – " + date(order.end), t[order.state]];
    if (order.code) lines.push(breakdown(order,order.amount));
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([lines.join("\n")], { type: "text/plain;charset=utf-8" }));
    link.download = "sandbox-" + order.receipt + ".txt";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }

  const open = history?.orders.some(order => ["pending", "initiated"].includes(order.state));
  const changeFilter = (field: "state" | "provider", value: string) => {
    setOffset(0); setDetail(undefined); setFilter({ ...filter, [field]: value });
  };
  return <div className="membership billing">
    {!admin && <section className="checkout">
      <div className="bill-line"><h2>{t.title}</h2><strong>{money((price ?? 0) * 100)} · {t.duration}</strong></div>
      <p>{t.document}</p>
      {active && !paid ? <p>{t.grant}</p> : open ? <p>{t.guide}</p> : <fieldset disabled={busy}>
        <legend>{t.method}</legend>
        <div className="bill-methods">{methods.map(method => {
          const available = history?.providers?.includes(method);
          return <label key={method}><input type="radio" name="payment" value={method} checked={provider === method}
            disabled={!available} onChange={() => setProvider(method)} />{label(method)} {!available && <small>{t.unavailable}</small>}</label>;
        })}</div>
        {process.env.NEXT_PUBLIC_GROWTH_DEMO==="true" && provider==="mock" && <>
          <div className="bill-line">
            <label htmlFor="promo">{ne?"नमुना छुट कोड (ऐच्छिक)":"Demo promotion code (optional)"}
              <input id="promo" name="promo" value={code} maxLength={24} autoComplete="off"
                onChange={e=>{setOffer(undefined);setConfirm("");setCode(e.target.value.trim().toUpperCase());}}/>
            </label>
            <button type="button" disabled={!code} onClick={()=>void run("quote","",{code})}>{ne?"छुट लागू गर्नुहोस्":"Apply code"}</button>
          </div>
          {offer && <p role="status" data-quote>{ne?"मूल मूल्य − छुट = तिर्नुपर्ने रकम":"Original − discount = payable"}<br/>{breakdown(offer,offer.payable)}</p>}
          {error && code && <p role="alert">{ne?"कोड, म्याद वा सीमा जाँचेर फेरि लागू गर्नुहोस्।":"Check the code, expiry or limits and apply again."}</p>}
        </>}
        <div className="bill-line">
          {provider === "mock" && <label>{t.scenario}<select name="scenario" value={scenario} onChange={e => setScenario(e.target.value)}>
            {outcomes.map(item => <option key={item} value={item}>{t[item]}</option>)}</select></label>}
          {confirm === key ? <><button type="button" onClick={() => void run("start", "", {
            promotion: offer && {code:offer.code, revision:offer.revision, policy:offer.policy, payable:offer.payable},
            request_id: crypto.randomUUID(), expected_npr: price, provider, scenario: provider === "mock" ? scenario : undefined,
          })}>{t.confirm}</button><button type="button" onClick={() => setConfirm("")}>{t.back}</button></> :
            <button type="button" disabled={!history?.providers?.includes(provider) || Boolean(code && !offer)} onClick={() => setConfirm(key)}>{action}</button>}
        </div>
      </fieldset>}
    </section>}
    {admin && <section className="checkout">
      <h2>{t.total} · {money(history?.total ?? 0)}</h2>
      <div className="bill-line">
        <label>{t.provider}<select name="provider" value={filter.provider} onChange={e => changeFilter("provider", e.target.value)}>
          <option value="">{t.all}</option>{methods.map(m => <option key={m} value={m}>{label(m)}</option>)}</select></label>
        <label>{t.state}<select name="state" value={filter.state} onChange={e => changeFilter("state", e.target.value)}>
          <option value="">{t.all}</option>{states.map(s => <option key={s} value={s}>{t[s]}</option>)}</select></label>
      </div>
    </section>}
    <div role="status" className="bill-status">{busy ? t.processing : error ? admin && !history ? t.disabled : t.error : detail && t[detail.state]}</div>
    {error && <button onClick={() => void run("list")}>{t.retry}</button>}
    {detail && <section className="member-audit" data-state={detail.state}>
      <h3>{t.detail} · {money(detail.amount)}</h3>
      <p>{t.order} · {detail.id}</p>
      {detail.code && <p>{breakdown(detail,detail.amount)}</p>}
      {detail.start && <p>{t.period} · {date(detail.start)} – {date(detail.end)}</p>}
      {["failed", "cancelled", "expired"].includes(detail.state) && <p>{t.retryOrder}</p>}
      {detail.review && <p>{t.settle} · {review(detail.review)}</p>}
      {admin && <>
        <p>{t.account} · {detail.account}</p><p>{t.reference} · {detail.reference ?? "—"}</p>
        <p>{t.transaction} · {detail.transaction ?? "—"}</p>
        <p>{t.events} · {detail.events?.map(e => t[e.kind] + " " + date(e.at)).join(" / ")}</p>
        <p>{t.refundNote}</p>
        <div className="bill-line"><button disabled={busy} onClick={() => void run("verify", detail.id)}>{t.reconcile}</button>
          {detail.verified && !detail.review && <button disabled={busy} onClick={() => confirm === detail.id ?
            void run("refund-review", detail.id) : setConfirm(detail.id)}>{confirm === detail.id ? t.request : t.refund}</button>}</div>
      </>}
    </section>}
    <section className="member-audit"><h2>{t.history}</h2>
      {history?.orders.length === 0 && <p>{t.empty}</p>}
      {history?.orders.map(order => <article key={order.id} className="bill-line">
        <div><strong>{label(order.provider)} · {money(order.amount)}</strong><div>{date(order.created)} · {t[order.state]}</div>
          <small>{order.id}</small>
          {order.code && <div>{breakdown(order,order.amount)}</div>}
          {order.review && <div>{review(order.review)}</div>}
          {["pending","initiated"].includes(order.state) && <div>{t.until} · {date(order.expires)}</div>}
        </div>
        {admin ? <button disabled={busy} onClick={() => void run("detail", order.id)}>{t.detail}</button> :
          order.receipt ? <button onClick={() => download(order)}>{t.receipt}</button> :
          ["pending","initiated"].includes(order.state) && <button disabled={busy} onClick={() => void run("verify", order.id, {})}>{t.check}</button>}
      </article>)}
      <div className="bill-line">{offset > 0 && <button onClick={() => setOffset(offset - 20)}>{t.previous}</button>}
        {history?.more && <button onClick={() => setOffset(offset + 20)}>{t.next}</button>}</div>
    </section>
  </div>;
}
