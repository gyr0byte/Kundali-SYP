import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {join} from "node:path";
import test from "node:test";
import {chromium} from "playwright";

const output=process.env.KUNDALI_UNIFIED_OUTPUT;
const web="http://127.0.0.1:3271";
const api="http://127.0.0.1:8471";

test("V2-K disposable connected three-panel journey",{skip:!output,timeout:900000},async()=>{
  assert.match(output,/^D:[/\\]/i);
  const passwords=JSON.parse(readFileSync(0,"utf8"));
  const password=passwords.user;
  const tokens=new Map();
  const call=async(actor,path,body,status,method=body?"POST":"GET")=>{
    const start=performance.now();
    const response=await fetch(api+"/api/v1"+path,{method,redirect:"error",headers:{
      Origin:web,"Content-Type":"application/json",...(actor?{Authorization:"Bearer "+tokens.get(actor)}:{})},
      body:body?JSON.stringify(body):undefined});
    console.log(method,path.replace(/[0-9a-f-]{32,}/g,"id"),response.status,Math.round(performance.now()-start));
    if(status)assert.equal(response.status,status);
    else assert.ok(response.ok,path);
    if(!response.ok||response.status===204)return;
    if(path.endsWith("/chart"))return response.headers.get("location").split("/").pop();
    return response.json();
  };
  const browser=await chromium.launch({args:["--no-proxy-server"]});
  const errors=[];
  const button=(p,name)=>p.getByRole("button",{name,exact:true}).first();
  const click=(p,name)=>button(p,name).click();
  const capture=async(p,name,width=1440)=>{
    await p.setViewportSize({width,height:1024});
    await p.evaluate(()=>document.fonts.ready.then(()=>true));
    await p.screenshot({mask:[p.locator("input[type=email],input[type=password],#invite0,#invite1"),p.getByText(/@example\.com/)],path:join(output,name+".png"),fullPage:true,style:"nextjs-portal{display:none!important}"});
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),name);
    console.log(name);
  };
  async function page(){
    const p=await browser.newPage({viewport:{width:1440,height:1024},reducedMotion:"reduce",permissions:["clipboard-read","clipboard-write"]});
    p.setDefaultTimeout(120000);
    p.on("pageerror",e=>errors.push(e.name));
    p.on("response",r=>{if(r.status()>=400)console.log(new URL(r.url()).pathname,r.status());});
    await p.route("**/*",r=>[api,web].includes(new URL(r.request().url()).origin)?r.continue():r.abort());
    return p;
  }
  async function login(name){
    const p=await page();
    await p.goto(web+"/login",{waitUntil:"commit"});
    await p.locator("#login-email").fill("demo-"+name+"@example.com");
    const login=p.waitForResponse(r=>r.url()===web+"/api/auth/login");
    await p.locator("#login-password").fill(passwords[name]??password);
    await p.locator("#login-password").press("Enter");
    tokens.set(name,(await (await login).json()).access_token);
    if(name==="astrologer"){
      await p.waitForURL(url=>url.pathname==="/astrologer");
      await click(p,"Consultations");
      await market(p).locator("fieldset:enabled").first().waitFor();
      return p;
    }
    const admin=name==="admin";
    await p.waitForURL(url=>url.pathname===(admin?"/admin":"/user"),{waitUntil:"commit"});
    await click(p,admin?"Campaigns & support":"Help & referrals");
    await p.locator(".growth article").waitFor();
    return p;
  }
  const ready=p=>p.locator('.growth[aria-busy=false]').waitFor();
  const report=async p=>{
    await click(p,"Analytics");
    await p.locator("[data-metric=qualified]").waitFor();
    await ready(p);
  };
  const matrix=async(p,name,selector=".growth")=>{
    await p.addScriptTag({path:"node_modules/axe-core/axe.min.js"});
    const issues=await p.evaluate(async()=> (await window.axe.run(document,{runOnly:{type:"tag",values:["wcag2a","wcag2aa","wcag21a","wcag21aa"]}})).violations.map(v=>[v.id,v.nodes.length]));
    console.log("axe",name,JSON.stringify(issues));
    for(const lang of ["en","ne"]){
      if(lang==="ne")await p.locator("button[lang=ne]").first().click();
      await p.locator(selector+"[lang="+lang+"] article").first().waitFor();
      for(const w of [1440,1280,820,768,390,320])await capture(p,name+"-"+lang+"-"+w,w);
      await p.setViewportSize({width:1440,height:1024});
    }
    await p.locator("button[lang=en]").first().click();
  };
  const market=p=>p.locator(".market");
  async function mutate(page,name) {
    const done=page.waitForResponse(r=>r.url().endsWith("/marketplace")&&r.request().method()==="GET");
    await click(market(page),name);
    assert.equal((await done).status(),200);
    await market(page).locator("fieldset:enabled").first().waitFor();
    console.log(name);
  }

  try{
    const admin=await login("admin");
    const candidate=(await call("admin","/admin/astrologers")).items[0];
    if(candidate.status==="pending")await call("admin","/admin/astrologers/"+candidate.user_id+"/approve",{},204);
    for(const path of ["knowledge/sources","calculation-quality","ai-quality","audit"])
      await call("admin","/admin/"+path);
    const id=crypto.randomUUID().slice(0,8);
    const code="DEMO-"+id.toUpperCase();
    const time=day=>new Date(Date.now()+day*86400000).toISOString().slice(0,16);
    if(!await admin.locator("#campaign").isVisible())await admin.locator(".growth summary").click();
    for(const [field,value] of Object.entries({campaign:"Demo · नमुना",code,en:"Synthetic Plus offer for testing.",ne:"परीक्षणका लागि नमुना प्लस प्रस्ताव।",starts:time(-1),ends:time(2),value:"15",capacity:"4",per_user:"1"}))
      await admin.locator("#"+field).fill(value);
    await capture(admin,"draft");
    await click(admin,"Save draft");
    const card=admin.locator(".growth article section").filter({hasText:code});
    await click(card,"Activate");
    await button(card,"Pause").waitFor();
    await capture(admin,"campaign");
    const pro=await login("astrologer");
    await call("astrologer","/review/queue");
    await call("astrologer","/review/stats");
    await call("astrologer","/astrologer/knowledge-contributions",{title:"Synthetic Moon",language:"en",passage:"The Moon is a symbol in this test.",applicability:{topic:"planet_general",planet:"Moon"},limitations:"Unpublished test draft only."});
    await call("astrologer","/astrologer/knowledge-contributions");
    const listing=(await call("astrologer","/marketplace")).listings[0];
    if(!listing){
      await mutate(pro,"Save profile");
      await pro.locator("#topic-new").selectOption("kundali");
      await mutate(pro,"Add service");
      await mutate(pro,"Request publication");
      await click(admin,"Marketplace");
      await mutate(admin,"Approve listing");
      await click(admin,"Campaigns & support");
    }
    await click(market(pro),"Refresh");
    const start=new Date(Date.now()+3*86400000).toISOString().slice(0,10)+"T14:30";
    if(!await market(pro).getByRole("button",{name:"Withdraw",exact:true}).count()){
      await pro.locator("#market-start").fill(start);
      await mutate(pro,"Add time");
    }
    await matrix(pro,"availability",".market");
    const sender=await login("user");
    await click(sender,"Copy code");
    const referral=await sender.evaluate(()=>navigator.clipboard.readText());
    assert.equal(referral,await sender.locator("#invite0").inputValue());
    const link=await sender.locator("#invite1").inputValue();
    assert.equal(link,web+"/register#ref="+referral);
    const signup=await page();
    await signup.goto(link);
    await signup.waitForFunction(v=>document.querySelector("#referral")?.value===v,referral);

    await signup.locator("#register-email").fill("demo-"+id+"@example.com");
    await signup.locator("#register-password").fill(password);
    await signup.locator("#register-confirm-password").fill(password);
    await signup.locator("#register-confirm-password").press("Enter");
    await signup.waitForURL(url=>url.pathname==="/login");
    await signup.close();
    const user=await login(id);
    await user.getByText("Your registration used a referral.").waitFor();
    const pair={};
    for(const role of ["bride","groom"]){
      const {id:profile_id}=await call(id,"/profiles",{label:"Synthetic "+role,input_calendar:"AD",
        entered_date:role==="bride"?"2000-01-10":"2001-03-10",time_certainty:"exact",time_local:"12:00",
        latitude:27.7,longitude:85.3,place_name:"Synthetic",timezone:"Asia/Kathmandu"});
      const snapshot_id=await call(id,"/profiles/"+profile_id+"/chart",{});
      pair[role]={profile_id,snapshot_id};
    }
    const chart="/charts/"+pair.bride.snapshot_id;
    await call("user",chart,null,404);
    await call(id,chart+"/divisions/d9");
    await call(id,chart+"/divisions/d2",null,403);
    await call(id,"/subscription/reports",null,403);
    await call(id,"/milan",pair);
    await call(id,"/panchang",{calendar:"AD",date:"2026-12-23",latitude:27.7,longitude:85.3,timezone:"Asia/Kathmandu"});
    await call(id,"/alerts/subscribe",{bodies:["mars"],opt_in:true});
    await call(id,"/alerts/subscriptions");
    await call(id,"/alerts/notifications");
    await click(user,"Offers");
    const offer=user.locator(".growth article section").filter({hasText:code});
    await click(offer,"Copy code");
    assert.equal(await user.evaluate(()=>navigator.clipboard.readText()),code);
    await capture(user,"offers",390);
    await click(offer,"Membership");
    await user.locator("#promo").fill(code);
    await click(user,"Apply code");
    await user.locator("[data-quote]").waitFor();
    assert.match(await user.locator("[data-quote]").innerText(),/299.00.*44.85.*254.15/);
    await capture(user,"quote",320);
    await click(user,"Upgrade to Plus");
    const payment=user.waitForResponse(r=>r.url().endsWith("/verify")&&r.request().method()==="POST");
    await click(user,"Confirm sandbox order");
    const order=await (await payment).json();
    assert.deepEqual([order.original,order.discount,order.amount,order.state],[29900,4485,25415,"delivered"]);
    await user.locator(".billing [data-state=delivered]").waitFor();
    await capture(user,"verified",390);
    await user.setViewportSize({width:1440,height:1024});
    const replay=await Promise.all([1,2].map(()=>call(id,"/billing/"+order.id+"/verify",{})));
    for(const row of replay)assert.equal(row.receipt,order.receipt);
    assert.equal((await call(id,"/subscription")).revision,order.receipt);
    for(const division of ["d2","d3","d7","d9","d10","d12"])await call(id,chart+"/divisions/"+division);
    const yoga=await call(id,chart+"/yogas");
    assert.equal(yoga.results.length,8);
    assert.ok(yoga.manglik);
    await call(id,"/panchang/month",{calendar:"AD",date:"2026-12-23",timezone:"Asia/Kathmandu"});
    await call(id,"/chat?format=prototype",{question:"What is my Moon sign?",language:"en",snapshot_id:pair.bride.snapshot_id});
    await click(user,"Astrologers");
    await user.locator("#market-search").fill("Tara");
    await user.locator("#market-open").check();
    await market(user).locator("article section button").first().click();
    await user.locator("#market-snapshot").selectOption({index:1});
    await capture(user,"consent");
    await mutate(user,"Request appointment");
    await market(user).locator("article [data-state=requested]").waitFor();
    await capture(user,"requested");
    await click(market(pro),"Refresh");
    await click(market(pro),"Appointments");
    await click(market(pro),"View shared chart");
    await market(pro).getByText(/Shared placements/).waitFor();
    await capture(pro,"evidence");
    await mutate(pro,"Confirm");
    await click(market(user),"Refresh");
    await market(user).locator("article [data-state=confirmed]").waitFor();
    await market(user).locator("details summary").first().click();
    await market(user).locator("details [data-state=confirmed]").first().waitFor();

    const workspace=await call(id,"/marketplace");
    assert.ok(workspace.notices.some(n=>n.state==="confirmed"));
    const booking=workspace.bookings[0];
    assert.equal(booking.state,"confirmed");
    const appointment="/marketplace/appointments/"+booking.id;
    await call(id,appointment,{action:"revoke"});
    await call("astrologer",appointment+"/evidence",null,404);
    await click(market(user),"Refresh");
    await capture(user,"confirmed");
    await click(user,"Help & referrals");
    await click(user,"Support");
    await user.locator("#category").selectOption("billing");
    await user.locator("#subject").fill("Demo · Manual renewal");
    await user.locator("#message").fill("Where can I renew? <b>Demo</b>");
    await click(user,"Create ticket");
    const thread=user.locator("[data-ticket]");
    await thread.waitFor();
    assert.equal(await thread.locator("blockquote b").count(),0);
    const ticket=await thread.getAttribute("data-ticket");
    await ready(user);
    await click(user,"Back to list");
    await click(admin,"Support");
    await admin.locator("#key").fill(ticket);
    await click(admin,"Filter");
    await admin.locator(".grow-ticket").filter({hasText:ticket}).click();
    await admin.locator("#transition").selectOption("resolved");
    await admin.locator("#reply").fill("Open Membership and choose Renew Plus. · सदस्यतामा प्लस नवीकरण रोज्नुहोस्।");
    await click(admin,"Send update");
    await admin.locator("[data-staff=true]").waitFor();
    await capture(admin,"resolution");
    await click(user,"Refresh");
    await ready(user);
    await user.getByText("New support updates").waitFor({timeout:10000});
    await capture(user,"notice",390);
    await user.locator(".growth section[role=status] button").first().click();
    await thread.locator("[data-staff=true]").waitFor();
    await ready(user);
    await matrix(user,"support");
    await click(user,"Help center");
    await user.locator("#help-search").fill("renewal");
    await user.locator(".growth summary").press("Enter");
    await capture(user,"help",320);
    await click(sender,"Refresh");
    await ready(sender);
    assert.equal(await sender.locator("[data-metric=qualified]").innerText(),"1");

    await report(admin);
    for(const [k,v] of Object.entries({registrations:"1",qualified:"1",attempts:"1",redemptions:"1",savings:"NPR 44.85",tickets:"1",resolved:"1",outstanding:"0",refund_review:"0",refunded:"0"}))
      assert.equal(await admin.locator("[data-metric="+k+"]").innerText(),v,k);
    await matrix(admin,"report");
    await call("user","/growth/tickets/"+ticket,null,404);
    await call(id,"/analytics/business",null,403);
    await call("admin","/admin/billing");
    await call("astrologer","/analytics/mine");
    const summary=await call("admin","/analytics/business");
    console.log("totals",JSON.stringify(summary.summary));
    assert.equal(summary.summary.gross_paisa,25415);
    assert.equal(summary.appointments.confirmed,1);
    assert.equal(summary.summary.registered,4);
    assert.equal(summary.summary.snapshots,2);
    assert.equal(summary.summary.purchased,1);
    await click(admin,"Business analytics");
    assert.equal(await admin.locator(".insights [data-metric=requests]").first().innerText(),"1");
    await capture(admin,"business");
    await click(pro,"Appointment insights");
    assert.equal(await pro.locator(".insights [data-metric=requests]").first().innerText(),"1");
    await capture(pro,"personal-insights");
    await call(id,"/me/export");
    assert.deepEqual(errors,[]);
  }finally{await browser.close();}
});
