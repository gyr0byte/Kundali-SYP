"use client";

import {useEffect,useEffectEvent,useRef,useState,type FormEvent} from "react";
import {apiRequest} from "@/lib/api/client";
import {createScopedAuthConfig} from "@/lib/api/reviews";
import {formatReviewTimestamp} from "@/lib/reviews/format";
import type {Locale} from "@/lib/kundali/types";
import {useAuthSession} from "./auth/AuthSessionProvider";
import {GrowthHelp} from "./GrowthHelp";
import "./growth.css";

export const growthEnabled=process.env.NEXT_PUBLIC_GROWTH_DEMO==="true";
type Props={owner:string;locale:Locale;admin?:boolean;membership?:()=>void};
type Campaign={redeemed?:number;id:string;revision:string;code:string;name:string;en:string;ne:string;state:string;starts:string;ends:string;kind:string;value:number;per_user:number;capacity:number;discount:number|null};
type Home={campaigns:Campaign[];code?:string;registered:number;qualified:number;attributed:boolean;history:{day:string;paid:boolean}[];notices?:{ticket:string;at:string;state:string;id:string}[]};
type Summary={id:string;subject:string;category:string;state:string;created:string;updated:string;sequence:number};
type Ticket=Summary & {entries:{at:string;message:string;state:string;staff:boolean}[]};
type Report={span:{start:string;end:string;as_of:string};metrics:Record<string,number|null>};
const categories=["account","billing","marketplace","technical","feedback"];
const nextStates:Record<string,string[]>={open:["in_progress","resolved"],in_progress:["resolved"],resolved:["closed"],closed:[]};
const copy:Record<string,[string,string]>={
  account:["Account and security","खाता र सुरक्षा"],billing:["Subscription and payment","सदस्यता र भुक्तानी"],marketplace:["Marketplace and appointments","बजार र भेटघाट"],technical:["Technical issue","प्राविधिक समस्या"],feedback:["Product feedback","उत्पादनबारे सुझाव"],
  open:["Open","खुला"],in_progress:["In progress","काम हुँदैछ"],resolved:["Resolved","समाधान भयो"],closed:["Closed","बन्द"],
  draft:["Draft","मस्यौदा"],active:["Active","सक्रिय"],paused:["Paused","रोकिएको"],expired:["Expired","म्याद सकिएको"],archived:["Archived","अभिलेखमा"],
  registrations:["Attributed registrations","निमन्त्रणाबाट दर्ता"],qualified:["Qualified referrals","योग्य निमन्त्रणा"],attempts:["Promotion orders","छुट अर्डर"],redemptions:["Verified redemptions","प्रमाणित छुट प्रयोग"],savings:["Synthetic discount","नमुना छुट"],refund_review:["Refund reviews now","हाल फिर्ता समीक्षा"],refunded:["Reported refunds now","हाल फिर्ता जनाइएका"],tickets:["Tickets created","खोलिएका टिकट"],seconds:["Mean seconds to first resolution","पहिलो समाधानको औसत सेकेन्ड"],outstanding:["Outstanding now","हाल बाँकी"],
  offers:["Offers","प्रस्ताव"],campaigns:["Campaigns","अभियान"],refer:["Refer a friend","साथीलाई निमन्त्रणा"],support:["Support","सहायता"],help:["Help center","सहायता केन्द्र"],report:["Analytics","विश्लेषण"],
};

export function Growth({owner,locale,admin=false,membership}:Props){
  const session=useAuthSession();
  const ne=locale==="ne";
  const t=(en:string,np:string)=>ne?np:en;
  const label=(k:string)=>copy[k][ne?1:0];
  const number=(n:number)=>Number(n).toLocaleString(ne?"ne-NP":"en-US");
  const money=(n:number)=>t("NPR ","रु. ")+(n/100).toLocaleString(ne?"ne-NP":"en-US",{minimumFractionDigits:2,maximumFractionDigits:2});
  const date=(s:string)=>formatReviewTimestamp(s,locale,"—");
  const [tab,setTab]=useState(admin?"campaigns":"refer");
  const [home,setHome]=useState<Home>();
  const [queue,setQueue]=useState<{count:number;items:Summary[]}>();
  const [ticket,setTicket]=useState<Ticket>();
  const [report,setReport]=useState<Report>();
  const [days,setDays]=useState(30);
  const [query,setQuery]=useState("");
  const [offset,setOffset]=useState(0);
  const [busy,setBusy]=useState(true);
  const [status,setStatus]=useState("");
  const controller=useRef<AbortController|null>(null);
  const tabs=admin?["campaigns","support","report"]:["refer","offers","support","help"];
  const notices=home?.notices??[];
  const link=home?.code?location.origin+"/register#ref="+home.code:"";
  const empty=<p>{t("No records yet.","अहिलेसम्म विवरण छैन।")}</p>;
  const warning=<p>{t("Use synthetic details only. Never include passwords, OTPs, banking PINs or provider secrets.","नमुना विवरण मात्र लेख्नुहोस्। पासवर्ड, ओटीपी, बैंक पिन वा सेवा प्रदायकका गोप्य विवरण नलेख्नुहोस्।")}</p>;

  async function run(path?:string,body?:object,selected?:string,filter=query,start=offset,period=days){
    controller.current?.abort();
    const request=new AbortController();
    controller.current=request;
    const signal=request.signal;
    const config=createScopedAuthConfig(session,owner,signal);
    const get=<T,>(url:string)=>apiRequest<T>("/growth"+url,{config,signal});
    const post=(url:string,data:object)=>apiRequest<{id:string}|null>("/growth"+url,{method:"POST",config,signal,body:data});
    setBusy(true);setStatus("");
    try{
      if(path){
        const saved=await post(path,body??{});
        if(path==="/tickets") selected=saved?.id;
        if(!signal.aborted)setStatus("saved");
      }
      if(selected){
        const detail=await get<Ticket>("/tickets/"+selected);
        if(!admin)await post("/tickets/"+selected+"/seen?sequence="+detail.sequence,{});
        if(!signal.aborted)setTicket(detail);
      }
      const data=await get<Home>("");
      if(!signal.aborted)setHome(data);
      const page=await get<{count:number;items:Summary[]}>("/tickets?offset="+start+"&"+filter);
      if(!signal.aborted)setQueue(page);
      if(admin && tab==="report"){
        const totals=await get<Report>("/report?days="+period);
        if(!signal.aborted)setReport(totals);
      }
      return !signal.aborted;
    }catch{
      if(!signal.aborted)setStatus("error");
      return false;
    }finally{
      if(!signal.aborted)setBusy(false);
    }
  }

  const reload=useEffectEvent(()=>void run());
  useEffect(()=>{
    const timer=setTimeout(reload,0);
    return ()=>{clearTimeout(timer);controller.current?.abort();};
    // Reload on entry. Filters and writes refresh explicitly.
  },[tab,owner]);

  async function copyValue(value:string){
    try{await navigator.clipboard.writeText(value);setStatus("copied");}
    catch{setStatus("clipboard");}
  }
  function fields(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    return Object.fromEntries(new FormData(event.currentTarget)) as Record<string,string>;
  }
  function draft(event:FormEvent<HTMLFormElement>){
    const form=event.currentTarget;
    const f=fields(event);
    const value=f.kind==="fixed"?Number(f.value.split(".")[0])*100+Number((f.value.split(".")[1]??"").padEnd(2,"0")):Number(f.value);
    if(!Number.isInteger(value)||!/^[0-9]+(\.[0-9]{1,2})?$/.test(f.value)){setStatus("error");return;}
    void run("/campaigns",{...f,value,product:"plus",version:1,code:f.code.trim().toUpperCase(),capacity:Number(f.capacity),per_user:Number(f.per_user),
      starts:new Date(f.starts+"+05:45").toISOString(),ends:new Date(f.ends+"+05:45").toISOString()}).then(ok=>{if(ok)form.reset();});
  }
  function options(list:string[]){return list.map(k=><option key={k} value={k}>{label(k)}</option>);}
  function page(start:number){setOffset(start);void run(undefined,undefined,undefined,query,start);}
  function view(id:string){setTicket(undefined);void run(undefined,undefined,id);}
  return <section className="growth" lang={locale} aria-busy={busy}>
    <header><strong>{t("Synthetic demonstration","नमुना प्रदर्शन")}</strong>
      <button disabled={busy} onClick={()=>void run(undefined,undefined,ticket?.id)}>{t("Refresh","ताजा गर्नुहोस्")}</button></header>
    <nav aria-label={t("Customer services","ग्राहक सेवा")}>{tabs.map(k=><button key={k} disabled={busy} aria-pressed={tab===k}
      onClick={()=>{setTab(k);setTicket(undefined);setQuery("");setOffset(0);setStatus("");}}>{label(k)}{k==="support" && notices.length>0?" · "+number(notices.length):""}</button>)}</nav>
    <div role={status==="error"?"alert":"status"}>{busy?t("Loading…","लोड हुँदैछ…"):status==="error"?t("Unable to complete the request. Check the fields and refresh before retrying.","अनुरोध पूरा भएन। विवरण जाँचेर ताजा गरेपछि पुनः प्रयास गर्नुहोस्।"):status==="saved"?t("Saved.","सुरक्षित भयो।"):status==="copied"?t("Copied.","प्रतिलिपि भयो।"):status==="clipboard"?t("Select and copy the text manually.","पाठ छानेर प्रतिलिपि गर्नुहोस्।"):""}</div>
    {tab==="help" && <GrowthHelp locale={locale}/>}
    {tab==="refer" && home?.code && <article>
      <h2>{label("refer")}</h2>
      <p>{t("Share only if you wish. Registration with your code counts once. The first verified mock purchase qualifies. There are no rewards. Copies, invitations sent and clicks are not tracked.","इच्छा भए मात्र साझा गर्नुहोस्। कोडबाट भएको दर्ता एकपटक गनिन्छ। पहिलो प्रमाणित नमुना खरिदले योग्यता दिन्छ। पुरस्कार छैन। प्रतिलिपि, पठाइएका निमन्त्रणा र क्लिक गणना हुँदैन।")}</p>
      {[[home.code,t("Referral code","निमन्त्रणा कोड"),t("Copy code","कोड प्रतिलिपि")],[link,t("Referral link","निमन्त्रणा लिङ्क"),t("Copy link","लिङ्क प्रतिलिपि")]].map(([value,title,action],i)=>
        <div className="grow-row" key={i}><label htmlFor={"invite"+i}>{title}<input id={"invite"+i} name={"invite"+i} readOnly value={value} onFocus={e=>e.target.select()}/></label>
          <button onClick={()=>void copyValue(value)}>{action}</button></div>)}
      <p>{home.attributed?t("Your registration used a referral.","तपाईंले निमन्त्रणाबाट दर्ता गर्नुभयो।"):t("No referral recorded for your registration.","तपाईंको दर्तामा निमन्त्रणा रेकर्ड छैन।")}</p>
      <dl>{(["registered","qualified"] as const).map(k=><div key={k}><dt>{label(k==="registered"?"registrations":k)}</dt><dd data-metric={k}>{number(home[k])}</dd></div>)}</dl>
      <h3>{t("Referral history · Nepal dates","निमन्त्रणा इतिहास · नेपालको मिति")}</h3>
      {!home.history.length && empty}
      {home.history.map((r,i)=><p key={i}>{r.day} · {r.paid?t("Qualified","योग्य"):t("Registered","दर्ता भयो")}</p>)}
    </article>}
    {(tab==="campaigns"||tab==="offers") && home && <article>
      <h2>{label(tab)}</h2>
      {admin?<details open={!home.campaigns.length}><summary>{t("New campaign","नयाँ अभियान")}</summary>
        <form onSubmit={draft}>
          <p>{t("Plus v1 only. Use Nepal time. Terms are fixed once saved. Activate a draft to offer it.","प्लस संस्करण १ मात्र। नेपालको समय प्रयोग गर्नुहोस्। सुरक्षित गरेपछि सर्त बदलिँदैनन्। प्रस्ताव गर्न मस्यौदा सक्रिय गर्नुहोस्।")}</p>
          <div className="grow-grid">
            <label htmlFor="campaign">{t("Campaign name","अभियानको नाम")}<input name="name" id="campaign" required maxLength={80}/></label>
            <label htmlFor="code">{t("Code · 4–24 letters A–Z, digits or hyphens","कोड · ४–२४ अक्षर A–Z, अङ्क वा हाइफन")}<input name="code" id="code" required minLength={4} maxLength={24}/></label>
            {["en","ne"].map(k=><label key={k} htmlFor={k}>{k==="en"?t("English description","अङ्ग्रेजी विवरण"):t("Nepali description","नेपाली विवरण")}<textarea id={k} name={k} lang={k} required maxLength={320}/></label>)}
            {["starts","ends"].map(k=><label key={k} htmlFor={k}>{k==="starts"?t("Start · NPT","सुरु · नेपाल समय"):t("End · NPT","अन्त्य · नेपाल समय")}<input id={k} type="datetime-local" name={k} required/></label>)}
            <label htmlFor="kind">{t("Discount type","छुटको प्रकार")}<select id="kind" name="kind"><option value="percent">{t("Percentage · 1–99","प्रतिशत · १–९९")}</option><option value="fixed">{t("Fixed · NPR","निश्चित · रु.")}</option></select></label>
            <label htmlFor="value">{t("Discount value","छुटको मान")}<input name="value" id="value" inputMode="decimal" maxLength={10} required/></label>
            {["capacity","per_user"].map(k=><label key={k} htmlFor={k}>{k==="capacity"?t("Total limit","कुल सीमा"):t("Per account","प्रति खाता")}<input id={k} type="number" min={1} max={100000} name={k} required/></label>)}
          </div>
          <button type="submit" disabled={busy}>{t("Save draft","मस्यौदा राख्नुहोस्")}</button>
        </form></details>:<p>{t("One code per mock Plus order. Copy a code and apply it in Membership before confirming. Availability is rechecked at checkout.","प्रति नमुना प्लस अर्डर एउटा कोड। कोड प्रतिलिपि गरी पुष्टि गर्नुअघि सदस्यतामा लागू गर्नुहोस्। अर्डर गर्दा उपलब्धता पुनः जाँचिन्छ।")}</p>}
      {!home.campaigns.length && empty}
      {home.campaigns.map(c=><section key={c.id}>
        <h3>{c.name} · {label(c.state)}</h3><p>{c[locale]}</p>
        <strong>{c.code} · {c.kind==="percent"?number(c.value)+"%":money(c.value)} · {t("Plus v1","प्लस संस्करण १")}</strong>
        <p>{date(c.starts)} – {date(c.ends)} · {t("Local time","स्थानीय समय")}</p>
        {admin && <p>{t("Lifetime redemptions","कुल छुट प्रयोग")} · {number(c.redeemed??0)}</p>}
        <p>{t("Total limit","कुल सीमा")} {number(c.capacity)} · {t("Per account","प्रति खाता")} {number(c.per_user)}</p>
        <div className="grow-row">{admin?<>{c.state!=="archived" && <>
          {c.state!=="expired" && <button disabled={busy} onClick={()=>void run("/campaigns/"+c.id,{revision:c.revision,state:c.state==="active"?"paused":"active"})}>{c.state==="active"?t("Pause","रोक्नुहोस्"):t("Activate","सक्रिय गर्नुहोस्")}</button>}
          <button disabled={busy} onClick={()=>void run("/campaigns/"+c.id,{revision:c.revision,state:"archived"})}>{t("Archive","अभिलेखमा राख्नुहोस्")}</button>
        </>}</>:<><button onClick={()=>void copyValue(c.code)}>{t("Copy code","कोड प्रतिलिपि")}</button><button onClick={membership}>{t("Membership","सदस्यता")}</button></>}</div>
      </section>)}
    </article>}
    {tab==="report" && <article><h2>{t("Synthetic activity","नमुना गतिविधि")}</h2>
      <label htmlFor="days">{t("Nepal days including today","आजसहित नेपालका दिन")}<select id="days" name="days" value={days} disabled={busy} onChange={e=>{const n=Number(e.target.value);setDays(n);setReport(undefined);void run(undefined,undefined,undefined,query,offset,n);}}>{[7,30,90].map(n=><option key={n} value={n}>{number(n)}</option>)}</select></label>
      {report && <><p>{report.span.start} – {report.span.end} · {date(report.span.as_of)}</p>
        <dl>{Object.entries(report.metrics).map(([k,v])=><div key={k}><dt>{label(k)}</dt><dd data-metric={k}>{v===null?"—":k==="savings"?money(v):number(v)}</dd></div>)}</dl>
        <p>{t("Retained events by date. Resolution counts each ticket once, even if reopened. Current queues and refunds cover all dates. Discounts are synthetic. No revenue is collected.","मितिअनुसार बाँकी रहेका घटना। फेरि खुले पनि समाधान एकपटक गनिन्छ। हालको सूची र फिर्ताले सबै मिति समेट्छन्। छुट नमुना हो। आम्दानी सङ्कलन हुँदैन।")}</p></>}
    </article>}
    {tab==="support" && <article><h2>{admin?t("Support queue","सहायता सूची"):t("My tickets","मेरा टिकट")}</h2>
      {notices.length>0 && <section role="status"><h3>{t("New support updates","नयाँ सहायता सूचना")}</h3>{notices.map(n=><button key={n.id} disabled={busy} onClick={()=>view(n.ticket)}>{label(n.state)} · {date(n.at)} · {n.ticket.slice(0,8)}</button>)}</section>}
      {!admin && !ticket && <details open={!queue?.count}><summary>{t("New ticket","नयाँ टिकट")}</summary>
        <form onSubmit={e=>{const data=fields(e);void run("/tickets",data);}}>
          <label htmlFor="category">{t("Category","वर्ग")}<select id="category" name="category">{options(categories)}</select></label>
          <label htmlFor="subject">{t("Subject","विषय")}<input id="subject" name="subject" required maxLength={100}/></label>
          {warning}<label htmlFor="message">{t("Message","सन्देश")}<textarea id="message" name="message" required maxLength={2000}/></label>
          <button type="submit" disabled={busy}>{t("Create ticket","टिकट खोल्नुहोस्")}</button>
        </form></details>}
      {ticket && <section data-ticket={ticket.id}>
        <button onClick={()=>setTicket(undefined)}>{t("Back to list","सूचीमा फर्कनुहोस्")}</button>
        <h3>{ticket.subject} · {label(ticket.state)}</h3>
        <p>{ticket.id} · {label(ticket.category)}</p>
        <p>{t("Created","खोलिएको")} {date(ticket.created)} · {t("Updated","अद्यावधिक")} {date(ticket.updated)}</p>
        {ticket.entries.map((e,i)=><blockquote key={i} data-staff={e.staff}><strong>{e.staff?label("support"):t("Customer","ग्राहक")} · {label(e.state)}</strong> · {date(e.at)}<p>{e.message}</p></blockquote>)}
        {ticket.state!=="closed" && <form key={ticket.sequence} onSubmit={e=>{const data=fields(e);void run("/tickets/"+ticket.id,{...data,sequence:ticket.sequence},ticket.id);}}>
          {warning}
          {admin && <label htmlFor="transition">{t("New status","नयाँ स्थिति")}<select id="transition" name="state" defaultValue={ticket.state}>{options([ticket.state,...nextStates[ticket.state]])}</select></label>}
          <label htmlFor="reply">{admin?t("Response or status change","जवाफ वा स्थिति परिवर्तन"):t("Follow-up","थप सन्देश")}<textarea name="message" id="reply" required={!admin} maxLength={2000}/></label>
          <button type="submit" disabled={busy}>{t("Send update","अद्यावधिक पठाउनुहोस्")}</button>
        </form>}
      </section>}
      {!ticket && <>
        <form className="grow-row" onSubmit={e=>{const f=fields(e);const q=new URLSearchParams(Object.entries(f).filter(([,v])=>v)).toString();setQuery(q);setOffset(0);void run(undefined,undefined,undefined,q,0);}}>
          <label htmlFor="filter">{t("Status","स्थिति")}<select id="filter" name="state"><option value="">{t("All","सबै")}</option>{options(Object.keys(nextStates))}</select></label>
          <label htmlFor="topic">{t("Category","वर्ग")}<select id="topic" name="category"><option value="">{t("All","सबै")}</option>{options(categories)}</select></label>
          <label htmlFor="key">{t("Ticket ID","टिकट नम्बर")}<input id="key" name="key" maxLength={36}/></label>
          <button type="submit" disabled={busy}>{t("Filter","छान्नुहोस्")}</button>
        </form>
        {queue && <><h3>{t("Matching tickets","मिल्ने टिकट")} · {number(queue.count)}</h3>
          {!queue.items.length && empty}
          {queue.items.map(r=><button className="grow-ticket" key={r.id} disabled={busy} onClick={()=>view(r.id)}>
            <strong>{r.subject} · {label(r.state)}</strong><span>{label(r.category)} · {date(r.updated)}</span><small>{r.id}</small>
          </button>)}
          {offset>0 && <button onClick={()=>page(offset-25)}>{t("Previous","अघिल्लो")}</button>}
          {offset+25<queue.count && <button onClick={()=>page(offset+25)}>{t("Next","अर्को")}</button>}
        </>}
      </>}
    </article>}
  </section>;
}
