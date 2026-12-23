import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {join} from "node:path";
import test from "node:test";
import {chromium} from "playwright";

const output=process.env.KUNDALI_GROWTH_OUTPUT;
const web="http://127.0.0.1:3271";
const api="http://127.0.0.1:8471";

test("V2-J isolated registration, mock checkout, support and reconciliation",{skip:!output,timeout:420000},async()=>{
  assert.match(output,/^D:[/\\]/i);
  const password=readFileSync(0,"utf8").trim();
  const browser=await chromium.launch({args:["--no-proxy-server"]});
  const errors=[];
  const button=(p,name)=>p.getByRole("button",{name,exact:true}).first();
  const click=(p,name)=>button(p,name).click();
  const capture=async(p,name,width=1440)=>{
    await p.setViewportSize({width,height:1024});
    await p.evaluate(()=>document.fonts.ready.then(()=>true));
    await p.screenshot({path:join(output,name+".png"),fullPage:true,style:"nextjs-portal{display:none!important}"});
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
    await p.locator("#login-password").fill(password);
    await p.locator("#login-password").press("Enter");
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
  const matrix=async(p,name)=>{
    for(const lang of ["en","ne"]){
      if(lang==="ne")await p.locator("button[lang=ne]").first().click();
      await p.locator(".growth[lang="+lang+"] article").waitFor();
      for(const w of [1440,1280,820,768,390,320])await capture(p,name+"-"+lang+"-"+w,w);
      await p.setViewportSize({width:1440,height:1024});
    }
    await p.locator("button[lang=en]").first().click();
  };
  try{
    const admin=await login("admin");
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
    const sender=await login("user");
    await click(sender,"Copy code");
    const referral=await sender.evaluate(()=>navigator.clipboard.readText());
    assert.equal(referral,await sender.locator("#invite0").inputValue());
    const link=await sender.locator("#invite1").inputValue();
    assert.equal(link,web+"/register#ref="+referral);
    const signup=await page();
    await signup.goto(link);
    await signup.waitForFunction(v=>document.querySelector("#referral")?.value===v,referral);
    await capture(signup,"registration",390);
    await signup.locator("#register-email").fill("demo-"+id+"@example.com");
    await signup.locator("#register-password").fill(password);
    await signup.locator("#register-confirm-password").fill(password);
    await signup.locator("#register-confirm-password").press("Enter");
    await signup.waitForURL(url=>url.pathname==="/login");
    await signup.close();
    const user=await login(id);
    await user.getByText("Your registration used a referral.").waitFor();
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
    await matrix(sender,"referral");
    await report(admin);
    for(const [k,v] of Object.entries({registrations:"1",qualified:"1",attempts:"1",redemptions:"1",savings:"NPR 44.85",tickets:"1",resolved:"1",outstanding:"0",refund_review:"0",refunded:"0"}))
      assert.equal(await admin.locator("[data-metric="+k+"]").innerText(),v,k);
    await matrix(admin,"report");
    assert.deepEqual(errors,[]);
  }finally{await browser.close();}
});
