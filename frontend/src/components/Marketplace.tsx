"use client";

import Image from "next/image";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { NEPALI_MONTHS, formatReviewNumber, toDevanagariDigits } from "@/lib/reviews/format";
import { ApiClientError, apiRequest } from "@/lib/api/client";
import { createScopedAuthConfig } from "@/lib/api/reviews";
import { PLANET_LABELS, ZODIAC_SIGNS } from "@/lib/kundali/constants";
import { instant, todayIn } from "@/lib/kundali/calendar";
import type { Locale } from "@/lib/kundali/types";
import { useAuthSession } from "./auth/AuthSessionProvider";
import { bios, languages, reasons, states, topics, zones,
  type Booking, type Data, type Evidence, type Listing, type Service, type Slot } from "./market-data";
import "./marketplace.css";

export const marketEnabled = process.env.NEXT_PUBLIC_MARKETPLACE_DEMO === "true";
type Props = {owner:string; locale:Locale; role:"user"|"astrologer"|"admin"};
type Choice = {listing:Listing;service:Service;slot:Slot;request_id:string};
const aliases = ["Tara","Kiran","Usha","Ravi","Asha","Indu","Arun","Nisha"];
const code = (id:string|null) => id?.slice(0,8) ?? "—";
const options = (values:Record<string,string[]>,i:number) => Object.entries(values).map(([key,value])=>
  <option key={key} value={key}>{value[i]}</option>);

export function Marketplace({owner,locale,role}:Props) {
  const session = useAuthSession();
  const pro = role==="astrologer", admin = role==="admin";
  const i = locale==="ne" ? 1 : 0;
  const t = (en:string,ne:string) => i ? ne : en;
  const [zone,setZone] = useState<string>(zones[0]);
  const [data,setData] = useState<Data>();
  const [busy,setBusy] = useState(true);
  const [issue,setIssue] = useState(0);
  const [saved,setSaved] = useState("");
  const [choice,setChoice] = useState<Choice>();
  const [evidence,setEvidence] = useState<{id:string;value:Evidence}>();
  const [filter,setFilter] = useState({search:"",language:"",topic:"",min:"",max:"",day:"",available:false});
  const [status,setStatus] = useState("");
  const [person,setPerson] = useState("");
  const [tab,setTab] = useState<"list"|"bookings"|"history"|"audit">("list");
  const request = useRef<AbortController|null>(null);
  const run = useCallback(async (path="",body?:object,view?:string) => {
    request.current?.abort();
    const controller = new AbortController();
    request.current=controller;
    const signal=controller.signal;
    const config=createScopedAuthConfig(session,owner,signal);
    setBusy(true);
    setIssue(0);
    setSaved("");
    setEvidence(undefined);
    try {
      if (view) {
        const value=await apiRequest<Evidence>("/marketplace/appointments/"+view+"/evidence",{config,signal});
        if (!signal.aborted) setEvidence({id:view,value});
        return;
      }
      if (body) {
        await apiRequest("/marketplace"+path,{method:"POST",body,config,signal});
        if (signal.aborted) return;
        setSaved(path);
        if (path==="/appointments") setTab("bookings");
      }
      const result=await apiRequest<Data>("/marketplace",{config,signal});
      if (!signal.aborted) { setData(result); setChoice(undefined); }
    } catch (error) {
      if (!signal.aborted) {
        setIssue(error instanceof ApiClientError ? error.status || 500 : 500);
        if (!body && !view) setData(undefined);
      }
    } finally { if (!signal.aborted) setBusy(false); }
  },[session,owner]);
  useEffect(()=>{
    const timer=window.setTimeout(()=>void run(),0);
    return ()=>{ clearTimeout(timer); request.current?.abort(); };
  },[run]);
  useEffect(()=>{
    if (!evidence) return;
    const clear=()=>setEvidence(undefined);
    const timer=window.setTimeout(clear,30000);
    document.addEventListener("visibilitychange",clear);
    return ()=>{clearTimeout(timer); document.removeEventListener("visibilitychange",clear);};
  },[evidence]);
  const number=(value:number)=>formatReviewNumber(value,locale);
  const when=(value:string)=>{
    const date=new Date(value);
    if(!i) return date.toLocaleString("en",{timeZone:zone,dateStyle:"medium",timeStyle:"short"});
    const [year,month,day]=todayIn(zone,date).split("-");
    const time=date.toLocaleTimeString("en-GB",{timeZone:zone,hour:"2-digit",minute:"2-digit"});
    return toDevanagariDigits([year,NEPALI_MONTHS[Number(month)-1],day,time].join(" "));
  };
  const start=(slot:Pick<Slot,"starts"|"bs">)=>when(slot.starts)+(zone===zones[0]&&slot.bs
    ? t(" · BS "," · वि.सं. ")+slot.bs.replace(/\d/g,d=>number(Number(d))) : "");
  const quote=(s:Pick<Service,"minutes"|"paisa">)=>number(s.minutes)+t(" min · NPR "," मिनेट · रु. ")+number(s.paisa/100);
  const submit=(e:FormEvent<HTMLFormElement>,fn:(v:FormData)=>void)=>{
    e.preventDefault();
    if(!busy) fn(new FormData(e.currentTarget));
  };
  const state=(s:keyof typeof states)=><span className="market-state" data-state={s}>{states[s][i]}</span>;
  const all=t("All","सबै");
  const empty=<p className="market-note">{t("Nothing to show here yet.","यहाँ अहिले कुनै विवरण छैन।")}</p>;
  const listing=data?.listings[0];
  const tabs={list:admin?t("Listing review","सूची समीक्षा"):pro?t("Profile and calendar","परिचय र पात्रो"):t("Directory","ज्योतिषी सूची"),
    bookings:t("Appointments","परामर्श समय"),history:t("History","इतिहास"),audit:t("Audit log","गतिविधि अभिलेख")};
  function decision(l:Listing,action:string,label:string){
    return <button type="button" onClick={()=>run("/review",{practitioner:l.practitioner,revision:l.revision,action})}>{label}</button>;
  }
  function serviceForm(l:Listing,s?:Service) {
    const id=s?.id??"new";
    return <form className="market-grid" key={id} onSubmit={e=>submit(e,v=>run("/service",{
      id:s?.id??null,revision:l.revision,topic:v.get("topic"),minutes:Number(v.get("minutes")),
      paisa:Math.round(Number(v.get("fee"))*100),enabled:v.has("enabled")}))}>
      <label>{t("Specialty","विशेषता")}<select name="topic" id={"topic-"+id} defaultValue={s?.topic}>{options(topics,i)}</select></label>
      <label>{t("Minutes","मिनेट")}<input required id={"minutes-"+id} name="minutes" type="number" min="10" max="180" defaultValue={s?.minutes??30}/></label>
      <label>{t("Indicative NPR","साङ्केतिक शुल्क (रु.)")}<input required id={"fee-"+id} name="fee" type="number" step=".01" min="0" max="100000" defaultValue={s?s.paisa/100:750}/></label>
      <label className="market-check"><input type="checkbox" name="enabled" id={"enabled-"+id} defaultChecked={s?.enabled??true}/>{t("Enabled","सक्रिय")}</label>
      <button>{s?t("Save changes","परिवर्तन राख्नुहोस्"):t("Add service","सेवा थप्नुहोस्")}</button>
    </form>;
  }
  function editor(l?:Listing){
    return <div key={l?.revision}>
      <article>
        <div className="market-line"><h2>{t("Marketplace profile","परामर्श परिचय")}</h2>{l&&state(l.state)}</div>
        <p>{t("Editing a profile or service returns the listing to draft. Existing bookings keep their original details.","परिचय वा सेवा फेर्दा सूची फेरि मस्यौदा बन्छ। पुराना अनुरोधका विवरण उही रहन्छन्।")}</p>
        <form onSubmit={e=>submit(e,v=>run("/profile",{name:v.get("name"),languages:v.get("languages"),bio:v.get("bio"),photo:v.has("photo"),revision:l?.revision??null}))}>
          <div className="market-grid">
            <label>{t("Synthetic name","नमुना नाम")}<select id="market-name" name="name" defaultValue={l?.name}>{aliases.map(a=><option key={a}>{a}</option>)}</select></label>
            <label>{t("Languages","भाषा")}<select id="market-langs" name="languages" defaultValue={l?.languages}>{options(languages,i)}</select></label>
          </div>
          <fieldset><legend>{t("Professional introduction","व्यावसायिक परिचय")}</legend>
            {Object.entries(bios).map(([key,copy])=><label className="market-check" key={key}><input type="radio" name="bio" id={"bio-"+key} value={key} defaultChecked={key===(l?.bio??"intro")}/>{copy[i]}</label>)}
          </fieldset>
          <label className="market-check"><input id="market-photo" type="checkbox" name="photo" defaultChecked={l?.photo}/>{t("Use my authorized synthetic photo if supplied by the operator","सञ्चालकले राखेको मेरो अधिकृत नमुना तस्बिर प्रयोग गर्नुहोस्")}</label>
          <button>{t("Save profile","परिचय राख्नुहोस्")}</button>
        </form>
      </article>
      {l&&<>
        <article><h2>{t("Services","सेवाहरू")}</h2>
          {l.services.map(s=><details key={s.id}><summary>{topics[s.topic][i]} · {quote(s)} {!s.enabled&&t("Disabled","निष्क्रिय")}</summary>
            <p>{topics[s.topic][i+2]}</p>{serviceForm(l,s)}</details>)}
          <h3>{t("New consultation","नयाँ परामर्श")}</h3>{serviceForm(l)}
          {l.services.some(s=>s.enabled)&&!["approved","pending"].includes(l.state)&&decision(l,"pending",t("Request publication","प्रकाशन अनुरोध गर्नुहोस्"))}
        </article>
        <article><h2>{t("Availability","उपलब्ध समय")}</h2>
          {l.state==="approved"?<form className="market-grid" onSubmit={e=>submit(e,v=>{
            const starts=instant(String(v.get("starts")),zone);
            if(!starts){setIssue(422);return;}
            void run("/slots",{service:v.get("service"),revision:l.revision,starts});
          })}>
            <label>{t("Service","सेवा")}<select required name="service" id="market-service">{l.services.filter(s=>s.enabled).map(s=><option key={s.id} value={s.id}>{topics[s.topic][i]} · {quote(s)}</option>)}</select></label>
            <label>{t("Start within 90 days","९० दिनभित्रको सुरु समय")} · {zone}<input required type="datetime-local" id="market-start" name="starts"/></label>
            <button>{t("Add time","समय थप्नुहोस्")}</button>
          </form>:<p>{t("Publish the listing before opening new times.","नयाँ समय राख्न पहिले सूची प्रकाशित गर्नुहोस्।")}</p>}
          {l.slots.map(s=><div key={s.id} className="market-line">{start(s)} – {when(s.ends)} · {topics[l.services.find(v=>v.id===s.service)!.topic][i]}
            <button type="button" onClick={()=>run("/slots/"+s.id+"/withdraw",{})}>{t("Withdraw","हटाउनुहोस्")}</button></div>)}
        </article>
      </>}
    </div>;
  }
  function directory(d:Data) {
    const entries=d.listings.map(l=>{
      const slots=l.slots.filter(s=>!filter.day||todayIn(zone,new Date(s.starts))===filter.day);
      const services=l.services.filter(s=>admin||(
        (!filter.topic||s.topic===filter.topic)&&s.paisa>=Number(filter.min)*100&&
        (!filter.max||s.paisa<=Number(filter.max)*100)&&
        (!(filter.available||filter.day)||slots.some(a=>a.service===s.id))&&
        (!filter.language||l.languages==="both"||l.languages===filter.language)&&
        [l.name,bios[l.bio][i],...topics[s.topic]].join(" ").toLowerCase().includes(filter.search.toLowerCase().trim())
      ));
      if(!admin&&!services.length)return null;
      return <article key={l.practitioner}>
        <div className="market-line">
          {l.image&&<Image unoptimized src={l.image} alt="" width={76} height={76}/>}
          <div><h2>{l.name} · {t("Synthetic","नमुना")}</h2><p>{languages[l.languages][i]}</p></div>
          {admin&&<>{state(l.state)}<strong>{l.eligible?t("Eligible","योग्य"):t("Ineligible","अयोग्य")}</strong></>}
        </div>
        <p>{bios[l.bio][i]}</p>
        {services.map(s=>{
          const times=slots.filter(a=>a.service===s.id);
          return <section key={s.id}>
            <div className="market-line"><h3>{topics[s.topic][i]}</h3><strong>{quote(s)}</strong></div>
            <p>{topics[s.topic][i+2]} {!s.enabled&&t("Disabled","निष्क्रिय")}</p>
            {!admin&&<div className="market-row">{times.length?times.map(slot=>
              <button key={slot.id} onClick={()=>setChoice({slot,listing:l,service:s,request_id:crypto.randomUUID()})}>{start(slot)}</button>)
              :t("No available times","उपलब्ध समय छैन")}</div>}
          </section>;
        })}
        {admin&&<div className="market-row"><small>{code(l.practitioner)}</small>
          {l.state==="pending"&&<>{l.eligible&&decision(l,"approved",t("Approve listing","सूची स्वीकृत गर्नुहोस्"))}
            {decision(l,"rejected",t("Reject","अस्वीकार गर्नुहोस्"))}</>}
          {l.state==="approved"&&decision(l,"unpublished",t("Unpublish","प्रकाशन रोक्नुहोस्"))}</div>}
      </article>;
    });
    return <>
      {!admin&&<div className="market-grid">
        <label>{t("Search","खोज्नुहोस्")}<input type="search" id="market-search" name="search" value={filter.search} onChange={e=>setFilter({...filter,search:e.target.value})}/></label>
        <label>{t("Specialty","विशेषता")}<select id="market-topic" name="specialty" value={filter.topic} onChange={e=>setFilter({...filter,topic:e.target.value})}><option value="">{all}</option>{options(topics,i)}</select></label>
        <label>{t("Language","भाषा")}<select id="market-language" name="language" value={filter.language} onChange={e=>setFilter({...filter,language:e.target.value})}><option value="">{all}</option>{options({en:languages.en,ne:languages.ne},i)}</select></label>
        {(["min","max"] as const).map(key=><label key={key}>{key==="min"?t("From NPR","न्यूनतम रु."):t("To NPR","अधिकतम रु.")}<input type="number" min={0} id={"market-"+key} name={key} value={filter[key]} onChange={e=>setFilter({...filter,[key]:e.target.value})}/></label>)}
        <label>{t("Available on","उपलब्ध मिति")}<input type="date" id="market-day" name="day" value={filter.day} onChange={e=>setFilter({...filter,day:e.target.value})}/></label>
        <label className="market-check"><input type="checkbox" id="market-open" name="available" checked={filter.available} onChange={e=>setFilter({...filter,available:e.target.checked})}/>{t("Open slots only","खाली समय मात्र")}</label>
      </div>}
      {entries.some(Boolean)?entries:<p className="market-note">{t("No matching listings. Try another date or clear your filters.","मिल्ने सूची भेटिएन। अर्को मिति रोज्नुहोस् वा छनोट हटाउनुहोस्।")}</p>}
    </>;
  }
  function review(c:Choice,d:Data){
    return <article>
      <h2>{t("Review your request","अनुरोध जाँच्नुहोस्")}</h2>
      <h3>{c.listing.name} · {topics[c.service.topic][i]}</h3>
      <p>{start(c.slot)} – {when(c.slot.ends)} · {zone}</p>
      <strong>{quote(c.service)}</strong>
      <p>{t("This request needs confirmation. It expires in 24 hours or at the start time, whichever comes first.","यस अनुरोधको पुष्टि हुनुपर्छ। २४ घण्टा वा परामर्श सुरु हुने समयमध्ये जुन पहिले आउँछ त्यसैबेला म्याद सकिन्छ।")}</p>
      <form onSubmit={e=>submit(e,v=>run("/appointments",{slot:c.slot.id,revision:c.listing.revision,request_id:c.request_id,snapshot:v.get("snapshot")||null}))}>
        <label>{t("Share a saved chart with ","सुरक्षित कुण्डली साझा गर्ने विकल्प · ")}{c.listing.name}
          <select id="market-snapshot" name="snapshot"><option value="">{t("Keep my charts private","मेरो कुण्डली गोप्य राख्नुहोस्")}</option>
            {d.charts.map(chart=><option key={chart.id} value={chart.id}>{when(chart.created_at)} · {code(chart.id)}</option>)}
          </select>
        </label>
        <p>{t("Only the chosen chart’s planets, signs, houses and time certainty are visible for this appointment. Birth details and chats stay private. Withdraw at any time in Appointments. Access ends when the booking closes, the session time ends, the profile changes or either account loses access.","यस परामर्शका लागि रोजेको कुण्डलीका ग्रह, राशि, भाव र समयको निश्चितता मात्र देखिन्छन्। जन्मविवरण र कुराकानी गोप्य रहन्छन्। परामर्श समयबाट जुनसुकै बेला अनुमति फिर्ता लिन सकिन्छ। अनुरोध वा समय सकिँदा, जन्मविवरण बदलिँदा वा कुनै खाता निष्क्रिय हुँदा पहुँच समाप्त हुन्छ।")}</p>
        {!d.charts.length&&<p>{t("No current timed charts saved.","हालको समयसहितको कुण्डली सुरक्षित छैन।")}</p>}
        <div className="market-row"><button>{t("Request appointment","समय अनुरोध गर्नुहोस्")}</button>
          <button type="button" onClick={()=>setChoice(undefined)}>{t("Go back","फर्कनुहोस्")}</button></div>
      </form>
    </article>;
  }
  function appointment(b:Booking,d:Data) {
    const active=b.state==="requested"||b.state==="confirmed";
    const action=(value:string,label:string)=><button type="button" onClick={()=>run("/appointments/"+b.id,{action:value})}>{label}</button>;
    const shared=evidence?.id===b.id?evidence.value:null;
    return <article key={b.id}>
      <div className="market-line"><h3>{b.name||t("Deleted account","हटाइएको खाता")} · {topics[b.topic][i]}</h3>{state(b.state)}</div>
      <p>{start(b)} – {when(b.ends)} · {quote(b)}</p>
      <small>#{code(b.id)} {b.state==="requested"&&t(" · Expires "," · म्याद ")+when(b.expires)}</small>
      <div className="market-row">
        {pro&&!b.mine&&b.state==="requested"&&<>{action("confirmed",t("Confirm","पुष्टि गर्नुहोस्"))}{action("declined",t("Decline","अस्वीकार गर्नुहोस्"))}</>}
        {pro&&!b.mine&&b.state==="confirmed"&&Date.parse(d.now)>=Date.parse(b.ends)&&action("completed",t("Mark complete","सम्पन्न जनाउनुहोस्"))}
        {active&&(admin||Date.parse(d.now)<Date.parse(b.starts))&&action("cancelled",t("Cancel appointment","परामर्श रद्द गर्नुहोस्"))}
        {b.shared&&b.mine&&action("revoke",t("Withdraw chart access","कुण्डलीको अनुमति फिर्ता लिनुहोस्"))}
        {pro&&!b.mine&&b.shared&&<button onClick={()=>shared?setEvidence(undefined):run("",undefined,b.id)}>{shared?t("Close chart","कुण्डली बन्द गर्नुहोस्"):t("View shared chart","साझा कुण्डली हेर्नुहोस्")}</button>}
      </div>
      {shared&&<section>
        <h3>{t("Shared placements","साझा ग्रहस्थिति")} · {shared.certainty==="exact"?t("Exact time","ठ्याक्कै समय"):t("Approximate time","अनुमानित समय")}</h3>
        <p>{t("Positions are computed astronomically. Traditional meanings are for cultural reflection and have no scientifically established predictive value.","ग्रहस्थिति खगोलीय गणनाबाट निकालिन्छ। परम्परागत अर्थ सांस्कृतिक मननका लागि हुन्। भविष्यवाणीका रूपमा यी वैज्ञानिक रूपले प्रमाणित छैनन्।")}</p>
        {shared.placements.map(p=><div key={p.planet} className="market-line"><strong>{PLANET_LABELS[p.planet]?.[locale]??p.planet}</strong>
          {ZODIAC_SIGNS.find(s=>s.en===p.sign)?.[locale]??p.sign} · {t("House ","भाव ")}{number(p.house)}</div>)}
      </section>}
    </article>;
  }
  const bookings=data?.bookings.filter(b=>(tab==="bookings")===["requested","confirmed"].includes(b.state)
    &&(!person||person===b.practitioner)&&(!status||status===b.state))??[];
  if(tab==="bookings") bookings.reverse();
  return <div className="market" data-heritage-surface="light" lang={locale}>
    <div className="market-head">
      <strong>{t("Synthetic consultations · Indicative fees only. No payment is charged.","नमुना परामर्श · शुल्क साङ्केतिक मात्र हो। पैसा लाग्दैन।")}</strong>
      <p>{t("For cultural reflection. A booking does not start a live consultation or guarantee an outcome.","सांस्कृतिक मननका लागि। समय लिँदैमा प्रत्यक्ष परामर्श सुरु हुँदैन र कुनै नतिजाको सुनिश्चितता हुँदैन।")}</p>
    </div>
    <div className="market-line">
      <label>{t("Time zone","समय क्षेत्र")}<select id="market-zone" name="zone" value={zone} onChange={e=>setZone(e.target.value)}>{zones.map(z=><option key={z}>{z}</option>)}</select></label>
      <button type="button" disabled={busy} onClick={()=>run()}>{t("Refresh","फेरि लोड गर्नुहोस्")}</button>
    </div>
    <div role="status">{busy?t("Loading…","लोड हुँदैछ…"):saved==="/appointments"?t("Request sent. Awaiting confirmation.","अनुरोध पठाइयो। पुष्टि हुन बाँकी छ।"):saved?t("Changes saved.","परिवर्तन सुरक्षित भयो।"):""}</div>
    {!!issue&&<p role="alert">{issue===404||issue===403?t("Unavailable for this account or selection. Refresh to check access.","यो खाता वा छनोटका लागि उपलब्ध छैन। पहुँच जाँच्न फेरि लोड गर्नुहोस्।"):issue===422?t("Check the date, time and values. Avoid clock changes.","मिति, समय र विवरण जाँच्नुहोस्। घडी फेरिने समय नछान्नुहोस्।"):t("Could not verify this change. Check availability, name and photo permission, then refresh before retrying.","परिवर्तन जाँच्न सकिएन। उपलब्ध समय, नाम र तस्बिरको अनुमति जाँचेर फेरि लोड गर्नुहोस्।")}</p>}
    {data&&<fieldset disabled={busy}>
      <div className="market-row">
        {(Object.keys(tabs) as (keyof typeof tabs)[]).filter(k=>k!=="audit"||admin).map(k=>
          <button key={k} aria-pressed={k===tab} onClick={()=>{setTab(k);setStatus("");setChoice(undefined);setEvidence(undefined);setSaved("");}}>{tabs[k]}</button>)}
      </div>
      {admin&&<p className="market-note">{t("Synthetic listings","नमुना सूची")} · {number(data.listings.length)}　{t("Total appointments","कुल परामर्श")} · {number(data.bookings.length)}　{states.requested[i]} · {number(data.bookings.filter(b=>b.state==="requested").length)}</p>}
      {tab==="list"?(pro?editor(listing):choice?review(choice,data):directory(data)):tab==="audit"?
        <article>{data.events.length?data.events.map((e,index)=><section key={index}>
          <strong>{(reasons[e.metadata.reason]??states[e.metadata.reason as keyof typeof states])?.[i]??t("Redacted event","गोप्य राखिएको घटना")}</strong> · {when(e.created_at)}
          <p>{states[e.metadata.before]?.[i]} {e.metadata.after&&" → "+states[e.metadata.after]?.[i]}</p>
          <small>{t("Actor","कर्ता")} {e.actor_id?code(e.actor_id):"—"} · #{code(e.target_id)}</small>
        </section>):empty}</article>:<>
        {tab==="bookings"&&<>
          <p className="market-note">{t("Either participant may cancel before the start time.","सुरु हुनुअघि दुवै पक्षले रद्द गर्न सक्छन्।")}</p>
          {data.notices.length>0&&<details><summary>{t("Appointment notifications","परामर्श सूचना")}</summary>
            {data.notices.map(n=><div className="market-line" key={n.appointment+n.state}>{state(n.state)} {when(n.created)} · #{code(n.appointment)}</div>)}</details>}
        </>}
        {admin&&<div className="market-grid">
          <label>{t("Status","स्थिति")}<select id="market-status" name="status" value={status} onChange={e=>setStatus(e.target.value)}>
            <option value="">{all}</option>{(tab==="bookings"?["requested","confirmed"] as const:["declined","cancelled","expired","completed"] as const).map(k=><option value={k} key={k}>{states[k][i]}</option>)}</select></label>
          <label>{t("Astrologer","ज्योतिषी")}<select id="market-person" name="person" value={person} onChange={e=>setPerson(e.target.value)}>
            <option value="">{all}</option>{data.listings.map(l=><option key={l.practitioner} value={l.practitioner}>{l.name}</option>)}</select></label>
        </div>}
        {bookings.length?bookings.map(b=>appointment(b,data)):empty}
      </>}
    </fieldset>}
  </div>;
}
