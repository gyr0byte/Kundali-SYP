import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import test from "node:test";
import { chromium } from "playwright";

const output = process.env.KUNDALI_MARKETPLACE_OUTPUT;
const web = "http://127.0.0.1:3271";
const api = "http://127.0.0.1:8471";

test("synthetic directory, moderation, sharing, confirmation and cancellation", { skip: !output, timeout: 510000 }, async () => {
  assert.match(output, /^D:[/\\]/i);
  const password = readFileSync(0,"utf8").trim();
  const browser = await chromium.launch({args:["--no-proxy-server"]});
  const errors = [];
  const click = (page,name) => page.getByRole("button",{name,exact:true}).first().click();
  const market = page => page.locator(".market");
  async function capture(page,label,width=1440) {
    await page.setViewportSize({width,height:1000});
    await page.evaluate(()=>document.fonts.ready.then(()=>true));
    await page.screenshot({path:join(output,label+".png"),fullPage:true,style:"nextjs-portal{display:none!important}"});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),label);
    console.log(label);
  }
  async function matrix(page,name) {
    for(const lang of ["en","ne"]) {
      if(lang==="ne") await page.locator("button[lang=ne]").first().click();
      await page.locator(".market[lang="+lang+"] article").first().waitFor();
      if(lang==="ne"&&name==="directory") assert.match(await market(page).innerText(),/वि.सं. [०-९]/);
      for(const width of [1440,820,390,320]) await capture(page,name+"-"+lang+"-"+width,width);
    }
    await page.setViewportSize({width:1440,height:1000});
    await page.locator("button[lang=en]").first().click();
    await page.locator(".market[lang=en]").waitFor();
  }
  async function login(role,section,email="demo-"+role+"@example.com") {
    const page=await browser.newPage({viewport:{width:1440,height:1000},reducedMotion:"reduce"});
    page.setDefaultTimeout(180000);
    page.on("pageerror",e=>errors.push(e.name));
    page.on("response",r=>{if(r.status()>=400) console.log(new URL(r.url()).pathname,r.status());});
    await page.route("**/*",r=>[api,web].includes(new URL(r.request().url()).origin)?r.continue():r.abort());
    await page.goto(web+"/login",{waitUntil:"commit"});
    await page.locator("#login-email").fill(email);
    await page.locator("#login-password").fill(password);
    await page.locator("#login-password").press("Enter");
    await page.waitForURL(url=>url.pathname==="/"+role,{waitUntil:"commit"});
    console.log(role);
    await click(page,section);
    await market(page).locator("fieldset:enabled").first().waitFor();
    page.setDefaultTimeout(16000);
    return page;
  }
  async function mutate(page,name) {
    const done=page.waitForResponse(r=>r.url().endsWith("/marketplace")&&r.request().method()==="GET");
    await click(market(page),name);
    assert.equal((await done).status(),200);
    await market(page).locator("fieldset:enabled").first().waitFor();
    console.log(name);
  }
  try {
    const email=crypto.randomUUID()+"@example.com";
    async function post(path,body,token) {
      const response=await fetch(api+"/api/v1"+path,{method:"POST",redirect:"error",headers:{
        "Content-Type":"application/json",...(token?{Authorization:"Bearer "+token}:{})},body:JSON.stringify(body)});
      assert.ok(response.ok,path+" "+response.status);
      return response.json();
    }
    await post("/auth/register",{email,password});
    const {access_token:token}=await post("/auth/login",{email,password});
    const {id}=await post("/profiles",{label:"Synthetic",input_calendar:"AD",entered_date:"2000-01-10",
      time_certainty:"exact",time_local:"12:00",latitude:27.7,longitude:85.3,place_name:"Synthetic",timezone:"Asia/Kathmandu"},token);
    await post("/profiles/"+id+"/chart",{},token);
    const pro=await login("astrologer","Consultations");
    await mutate(pro,"Save profile");
    await pro.locator("#topic-new").selectOption("kundali");
    if (await market(pro).locator("article details").count()===0) await mutate(pro,"Add service");
    else {
      await market(pro).locator("article details summary").first().click();
      await mutate(pro,"Save changes");
    }
    await mutate(pro,"Request publication");
    const admin=await login("admin","Marketplace");
    await matrix(admin,"review");
    await mutate(admin,"Approve listing");
    await click(market(pro),"Refresh");
    const start=new Date(Date.now()+3*86400000).toISOString().slice(0,10)+"T14:30";
    while(await market(pro).getByRole("button",{name:"Withdraw",exact:true}).count()) await mutate(pro,"Withdraw");
    await pro.locator("#market-start").fill(start);
    await mutate(pro,"Add time");
    await matrix(pro,"calendar");
    const user=await login("user","Astrologers",email);
    await user.locator("#market-search").fill("Tara");
    await user.locator("#market-open").check();
    await matrix(user,"directory");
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
    await matrix(user,"confirmed");
    await mutate(user,"Cancel appointment");
    await click(market(user),"History");
    await market(user).locator("article [data-state=cancelled]").waitFor();
    await capture(user,"history",320);
    await click(market(pro),"Refresh");
    await click(market(pro),"History");
    await market(pro).locator("article [data-state=cancelled]").first().waitFor();
    assert.equal(await market(pro).getByText("View shared chart").count(),0);
    await click(market(admin),"Refresh");
    await click(market(admin),"Audit log");
    await market(admin).getByText("Chart viewed").first().waitFor();
    await capture(admin,"audit");
    assert.deepEqual(errors,[]);
  } catch(error) {
    for(const [index,ctx] of browser.contexts().entries()) {
      const page=ctx.pages()[0];
      if(page) await page.screenshot({path:join(output,"issue-"+index+".png"),fullPage:true}).catch(()=>{});
    }
    throw error;
  } finally { await browser.close(); }
});
