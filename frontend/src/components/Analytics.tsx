"use client";

import { useEffect, useState } from "react";
import { apiRequest, ApiClientError } from "@/lib/api/client";
import { createScopedAuthConfig } from "@/lib/api/reviews";
import type { Locale } from "@/lib/kundali/types";
import { useAuthSession } from "./auth/AuthSessionProvider";
import { NEPALI_MONTHS, toDevanagariDigits } from "@/lib/reviews/format";
import { topics } from "./market-data";
import { bookingStates, exportDaily, keys, labels, orderStates, series,
  type Metric, type Report, type Series } from "./analytics-data";
import "./analytics.css";

export const analyticsEnabled = process.env.NEXT_PUBLIC_ANALYTICS_DEMO === "true";
type Props = { owner:string; locale:Locale; navigate?:(page:"billing"|"market")=>void };
const requestLabel = ["Requests","अनुरोध"];
const trendLabels = {...labels, requests:requestLabel};

export function Analytics({owner,locale,navigate}:Props) {
  const session=useAuthSession();
  const admin=!!navigate;
  const i=locale==="ne"?1:0;
  const t=(en:string,ne:string)=>i?ne:en;
  const [preset,setPreset]=useState("30");
  const [selection,setSelection]=useState({query:"days=30"});
  const [data,setData]=useState<Report>();
  const [error,setError]=useState(0);
  const [measure,setMeasure]=useState<Series>(admin?"registrations":"requests");

  useEffect(()=>{
    const controller=new AbortController();
    const {signal}=controller;
    const config=createScopedAuthConfig(session,owner,signal);
    const path="/analytics/"+(admin?"business":"mine")+"?"+selection.query;
    const timer=setTimeout(()=>{
      setData(undefined);
      setError(0);
      apiRequest<Report>(path,{signal,config}).then(value=>{
        if(!signal.aborted && value.window.synthetic && admin===("summary" in value)) setData(value);
        else if(!signal.aborted) setError(500);
      }).catch(e=>{
        if(!signal.aborted) setError(e instanceof ApiClientError?e.status||500:500);
      });
    },0);
    return ()=>{clearTimeout(timer);controller.abort();};
  },[session,owner,selection,admin]);

  const digits=(text:string)=>i?toDevanagariDigits(text):text;
  const format=(n:number)=>digits(n.toLocaleString("en",{maximumFractionDigits:1}));
  const value=(key:string,n:number)=>key==="gross_paisa"
    ? digits((n/100).toLocaleString("en",{minimumFractionDigits:2,maximumFractionDigits:2})) : format(n);
  const rate=(n:number,d:number)=>d?format(100*n/d)+"% · "+format(n)+"/"+format(d):t("No eligible records","योग्य अभिलेख छैन");

  const date=(s:string)=>{
    const [year,month,day]=s.split("-");
    return i?digits(day+" "+NEPALI_MONTHS[Number(month)-1]+" "+year)
      :new Date(s+"T00:00:00Z").toLocaleDateString("en",{dateStyle:"medium",timeZone:"UTC"});
  };
  const stamp=(s:string)=>{
    const d=new Date(s);
    const timeZone="Asia/Kathmandu";
    return date(d.toLocaleDateString("sv-SE",{timeZone}))+" · "+
      digits(d.toLocaleTimeString("en-GB",{timeZone,hour:"2-digit",minute:"2-digit"}));
  };
  const business=data && "summary" in data ? data : undefined;
  const s=business?.summary;
  const a=data?.appointments;
  const metrics=(...list:Metric[])=>s && <dl>{list.map(k=><div key={k}>
    <dt>{labels[k][i]}</dt><dd data-metric={k}>{value(k,s[k])}</dd>
  </div>)}</dl>;
  const peak=Math.max(0,...(data?.daily.map(row=>row[measure]??0)??[]));
  const columns:readonly Series[]=admin?series:["requests"];

  return <section className="insights" lang={locale} data-heritage-surface="light">
    <form onSubmit={event=>{
      event.preventDefault();
      const form=new FormData(event.currentTarget);
      const query=preset==="custom"?new URLSearchParams({start:String(form.get("start")),end:String(form.get("end"))}).toString():"days="+preset;
      setSelection({query});
    }}>
      <label htmlFor="period">{t("Reporting period","प्रतिवेदन अवधि")}
        <select id="period" name="period" value={preset} onChange={e=>setPreset(e.target.value)}>
          {[7,30,90].map(n=><option key={n} value={n}>{t("Last "+n+" days","पछिल्ला "+format(n)+" दिन")}</option>)}
          <option value="custom">{t("Custom · up to 90 days","आफैँ छान्नुहोस् · ९० दिनसम्म")}</option>
        </select>
      </label>
      {preset==="custom" && (["start","end"] as const).map(k=><label key={k} htmlFor={k}>
        {k==="start"?t("From (AD)","सुरु (ई.सं.)"):t("Through (AD)","अन्त्य (ई.सं.)")}
        <input type="date" required min="2000-01-01" id={k} name={k}/>
      </label>)}
      <button type="submit">{t("Update report","प्रतिवेदन अद्यावधिक")}</button>
      {business && <button type="button" onClick={()=>exportDaily(business)}>{t("Daily CSV · paisa","दैनिक CSV · पैसा")}</button>}
    </form>
    {error ? <p role="alert">{error===422?t("Choose up to 90 days ending no later than today.","आजसम्मको बढीमा ९० दिन छान्नुहोस्।"):t("Report unavailable. Check access and retry.","प्रतिवेदन उपलब्ध छैन। पहुँच जाँचेर फेरि प्रयास गर्नुहोस्।")}</p>
      : !data ? <p role="status">{t("Preparing report…","प्रतिवेदन तयार हुँदैछ…")}</p> : null}
    {data && a && <>
      <p role="status" className="period-note">
        <strong>{date(data.window.start)} – {date(data.window.end)}</strong>
        {data.window.partial && t(" · Today so far"," · आज हालसम्म")}
        <br/>{t("Synthetic records · Updated ","नमुना अभिलेख · अद्यावधिक ")}{stamp(data.window.as_of)} · Asia/Kathmandu
      </p>
      {s && <div className="highlights" data-heritage-surface="dark">
        {metrics("registrations","verified","gross_paisa","delivered")}
      </div>}
      <article>
        <div className="trend-title"><h2>{t("Daily trends","दैनिक प्रवृत्ति")}</h2>
          {admin && <label htmlFor="series">{t("Measure","सूचक")}
            <select id="series" name="series" value={measure} onChange={e=>setMeasure(e.target.value as Series)}>
              {columns.map(k=><option key={k} value={k}>{trendLabels[k][i]}</option>)}
            </select></label>}
        </div>
        {peak ? <figure>
          <figcaption>{trendLabels[measure][i]} · {t("Peak","उच्चतम")} {value(measure,peak)}</figcaption>
          <div className="bars" aria-hidden="true">{data.daily.map(row=><span key={row.day}
            style={{height:100*(row[measure]??0)/peak+"%"}}
            title={date(row.day)+" · "+value(measure,row[measure]??0)}/>)}</div>
          <div className="axis"><span>{date(data.window.start)}</span><span>{date(data.window.end)}</span></div>
        </figure>:<p>{t("No records for this measure in this period.","यस अवधिमा यस सूचकको अभिलेख छैन।")}</p>}
        <details><summary>{t("Daily figures","दैनिक विवरण")}</summary>
          <table><caption>{trendLabels[measure][i]}</caption>
            <tbody>{data.daily.map(row=><tr key={row.day}><th scope="row">{date(row.day)}</th><td>{value(measure,row[measure]??0)}</td></tr>)}</tbody>
          </table>
        </details>
      </article>
      {s && business && <>
        <div className="report-pair">
          <article><h2>{t("Accounts now","हालका खाता")}</h2>
            {metrics("registered","active","deactivated","free","plus","purchased","granted","expired_memberships")}
            <p>{t("All roles. Plans count active accounts only. Expired memberships are included in Free. Professional remains planned.","सबै भूमिका। योजनामा सक्रिय खाता मात्र गनिन्छन्। म्याद सकिएका सदस्य निःशुल्कमा पर्छन्। प्रोफेसनल योजनामा छ।")}</p>
          </article>
          <article><h2>{t("Marketplace now","हालको परामर्श सेवा")}</h2>
            {metrics("practitioners","published","services","available")}
            <p>{t("Services and open slots on published listings only. Quotes are unpaid.","प्रकाशित परिचयका सेवा र खाली समय मात्र। प्रस्तावित शुल्क उठाइएको छैन।")}</p>
          </article>
        </div>
        <article><h2>{t("Synthetic billing · period events","नमुना भुक्तानी · अवधिका घटना")}</h2>
          {metrics("attempts","verified","gross_paisa","delivered","new_periods","renewals","refund_requests","refund_reports")}
          <p>{t("Gross counts each verified order once, including payments held for review. Refund reports do not establish amounts. Net settlement, fees and profit are unavailable.","समीक्षामा रहेका समेत प्रत्येक प्रमाणित अर्डर एकपटक गनिन्छ। फिर्ता रिपोर्टले रकम खुलाउँदैन। खुद भुक्तानी, शुल्क र नाफाको विवरण उपलब्ध छैन।")}</p>
          <dl>
            <div><dt>{t("Checkouts verified to date","हालसम्म प्रमाणित प्रयास")}</dt><dd>{rate(s.converted,s.attempts)}</dd></div>
            <div><dt>{t("Ending periods extended in advance","अग्रिम नवीकरण भएका सकिएका अवधि")}</dt><dd>{rate(s.extended,s.endings)}</dd></div>
          </dl>
          <p>{t("Of orders opened in the period, how many were verified by now? Of paid periods ending in it, how many had a prepaid extension? All renewals are manual.","यस अवधिमा सुरु भएका प्रयासमध्ये हालसम्म कति प्रमाणित भए? यस अवधिमा सकिएका सशुल्क अवधिमध्ये कति अग्रिम नवीकरण भए? नवीकरण स्वचालित छैन।")}</p>
          {metrics("open_reviews","refund_flags")}
          {business.providers.length ? <table>
            <caption>{t("Current status of checkouts started in the period","अवधिमा सुरु भएका प्रयासको हालको अवस्था")}</caption>
            <thead><tr><th scope="col">{t("Status","अवस्था")}</th><th scope="col">{t("All","सबै")}</th>{business.providers.map(p=><th scope="col" key={p.provider}>{p.provider}</th>)}</tr></thead>
            <tbody>{keys(orderStates).map(k=><tr key={k}><th scope="row">{orderStates[k][i]}</th>
              <td>{format(business.providers.reduce((total,p)=>total+p[k],0))}</td>
              {business.providers.map(p=><td key={p.provider}>{format(p[k])}</td>)}</tr>)}</tbody>
          </table>:<p>{t("No checkout attempts.","भुक्तानी प्रयास छैन।")}</p>}
        </article>
      </>}
      <article><h2>{t("Appointment requests","परामर्श अनुरोध")} · <span data-metric="requests">{format(a.total)}</span></h2>
        <p>{t("Current outcomes for requests made in the period. Overdue requests count as expired.","यस अवधिका अनुरोधको हालको नतिजा। समय नाघेका अनुरोधको म्याद सकिएको मानिन्छ।")}</p>
        <div className="report-pair">
          <div>{keys(bookingStates).map(k=><div className="distribution" key={k}>
            <span>{bookingStates[k][i]}</span><meter aria-hidden="true" max={a.total||1} value={a[k]}/><strong>{format(a[k])}</strong>
          </div>)}</div>
          <dl>{keys(topics).map(k=><div key={k}><dt>{topics[k][i]}</dt><dd>{format(a[k])}</dd></div>)}</dl>
        </div>
        <dl>
          <div><dt>{t("Ever confirmed / all requests","पुष्टि भएका / सबै अनुरोध")}</dt><dd>{rate(a.ever_confirmed,a.total)}</dd></div>
          <div><dt>{t("Completed / ever confirmed past end time","सम्पन्न / अन्त्य समय बितेका पुष्टि भएका")}</dt><dd>{rate(a.completed,a.due)}</dd></div>
        </dl>
        <p>{t("Confirmation includes later cancellations. Undated requests excluded across all dates","पुष्टिपछि रद्द भएका पनि पुष्टिमा पर्छन्। मिति नभएर छुटेका सबै अनुरोध")} · {format(data.missing_dates)}</p>
      </article>
      {"upcoming" in data && <article><h2>{t("Next 10 confirmed appointments","आगामी १० पुष्टि भएका परामर्श")}</h2>
        {data.upcoming.length?data.upcoming.map(slot=><p key={slot.starts}>{stamp(slot.starts)} – {stamp(slot.ends)}</p>):<p>{t("No upcoming appointments.","आगामी परामर्श छैन।")}</p>}
      </article>}
      {s && <article><h2>{t("Recorded activity in the period","अवधिमा अभिलेखित गतिविधि")}</h2>
        {metrics("activity","snapshots","turns","notifications")}
        <p>{t("Distinct owners saved a chart or an Assistant exchange. Alerts measure creation only. Erasure and expiry can lower counts. Milan, Panchang, transit views, report downloads and retention are unavailable.","फरक खाताधनीले कुण्डली वा प्रश्नोत्तर सुरक्षित गरे। सूचना सिर्जना मात्र गनिन्छ। मेटिँदा वा म्याद सकिँदा सङ्ख्या घट्न सक्छ। मिलान, पञ्चाङ्ग, गोचर हेराइ, प्रतिवेदन डाउनलोड र पुनः प्रयोगको तथ्याङ्क उपलब्ध छैन।")}</p>
      </article>}
      {navigate && <footer><button onClick={()=>navigate("billing")}>{t("Billing","भुक्तानी")}</button>
        <button onClick={()=>navigate("market")}>{t("Marketplace","परामर्श बजार")}</button></footer>}
    </>}
  </section>;
}
