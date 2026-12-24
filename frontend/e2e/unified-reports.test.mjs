import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {join} from "node:path";
import test from "node:test";
import {chromium} from "playwright";

const output=process.env.KUNDALI_UNIFIED_OUTPUT;
const web="http://127.0.0.1:3271";
const api="http://127.0.0.1:8471/api/v1";
test("V2-K paid journey follow-up, report rechecks and session isolation",{skip:!output,timeout:480000},async()=>{
  const passwords=JSON.parse(readFileSync(0,"utf8"));
  const request=async(token,path,data,method=data?"POST":"GET",expected)=>{
    const response=await fetch(api+path,{method,headers:{Origin:web,"Content-Type":"application/json",
      ...(token?{Authorization:"Bearer "+token}:{})},redirect:"error",body:data?JSON.stringify(data):undefined});
    if(expected)assert.equal(response.status,expected,path);
    else assert.ok(response.ok,path+" "+response.status);
    if(response.status!==204 && response.ok)return response.json();
  };
  const admin=(await request(null,"/auth/login",{email:"demo-admin@example.com",password:passwords.admin})).access_token;
  const users=(await request(admin,"/admin/users?role=user")).items;
  const paid=[];
  for(const u of users)if((await request(admin,"/admin/subscriptions/"+u.id)).purchased)paid.push(u);
  assert.equal(paid.length,1);
  const browser=await chromium.launch({args:["--no-proxy-server"]});
  try{
    const ctx=await browser.newContext({viewport:{width:1440,height:980},reducedMotion:"reduce"});
    await ctx.route("**/*",r=>[web,new URL(api).origin].includes(new URL(r.request().url()).origin)?r.continue():r.abort());
    const page=await ctx.newPage();
    page.setDefaultTimeout(60000);
    page.on("response",r=>{if(r.status()>=400)console.log(r.status(),new URL(r.url()).pathname.replace(/[0-9a-f-]{32,}/g,"id"));});
    const login=async(email)=>{
      await page.goto(web+"/login");
      await page.locator("#login-email").fill(email);
      await page.locator("#login-password").fill(passwords.user);
      const response=page.waitForResponse(r=>r.url()===web+"/api/auth/login");
      await page.locator("#login-password").press("Enter");
      const token=(await (await response).json()).access_token;
      await page.waitForURL(web+"/user**");
      return token;
    };
    const owner=await login(paid[0].email);
    const profiles=(await request(owner,"/profiles")).items;
    const pair={};
    for(const role of ["bride","groom"]){
      const profile_id=profiles.find(p=>p.label==="Synthetic "+role).id;
      const {snapshot_id}=(await request(owner,"/charts?profile_id="+profile_id)).items[0];
      pair[role]={profile_id,snapshot_id};
    }
    console.log("profiles",profiles.length);
    const exported=await request(owner,"/me/export");
    assert.equal(exported.marketplace.bookings[0].own_snapshot,null);
    assert.equal(exported.growth.support.length,2);
    const reports=async(kind)=>{
      for(const lang of ["en","ne"]){
        await page.locator(".workspace-languages button[lang="+lang+"]").first().click();
        const control=page.locator("[data-report="+kind+"] button");
        await control.waitFor();
        const started=performance.now();
        const download=page.waitForEvent("download");
        await control.click();
        await (await download).saveAs(join(output,kind+"-"+lang+".pdf"));
        console.log(kind,lang,Math.round(performance.now()-started));
        await control.scrollIntoViewIfNeeded();
        await page.screenshot({path:join(output,kind+"-"+lang+".png"),style:"nextjs-portal{display:none!important}",mask:[page.getByText(/@example\.com/)]});
      }
    };
    await page.locator("#active-profile-select").selectOption(pair.bride.profile_id);
    await page.getByRole("button",{name:"Calculate Chart",exact:true}).click();
    await reports("kundali");
    await page.goto(web+"/user/milan");
    for(const [role,selection] of Object.entries(pair)){
      await page.locator("select[name="+role+"_profile]").selectOption(selection.profile_id);
      await page.locator("select[name="+role+"_snapshot]").selectOption(selection.snapshot_id);
    }
    await page.locator(".milan-actions button[type=submit]").click();
    await reports("milan");
    await page.goto(web+"/user");
    const stale=await ctx.newPage();
    await stale.goto(web+"/user");
    const privateOption=stale.locator("option",{hasText:"Synthetic bride"});
    await privateOption.first().waitFor({state:"attached"});
    const signOut=async()=>{
      await page.locator(".workspace-account summary").first().press("Enter");
      const response=page.waitForResponse(r=>r.url()===web+"/api/auth/logout" && r.request().method()==="POST");
      await page.getByRole("button",{name:"Sign out",exact:true}).click();
      assert.ok((await response).ok());
      await page.locator(".workspace-account").waitFor({state:"detached"});
    };
    await signOut();
    await privateOption.first().waitFor({state:"detached"});
    await login("demo-user@example.com");
    await page.goBack();
    for(const tab of [page,stale]){
      await tab.waitForTimeout(600);
      assert.equal(await tab.locator("option",{hasText:"Synthetic bride"}).count(),0);
      const cached=await tab.evaluate(async()=> (await Promise.all((await caches.keys()).map(async k=>
        (await (await caches.open(k)).keys()).map(r=>new URL(r.url).pathname)))).flat());
      assert.deepEqual(cached.sort(),["/brand/app-192.png","/brand/app-512.png","/brand/mask-512.png","/offline.html"]);
    }
    console.log("logout, stale tab, back, switched account, cache passed");
    // An authenticated visit to /login redirects back to the workspace.
    await page.goto(web+"/user");
    await signOut();
    await login(paid[0].email);
    const visible=page.locator("option",{hasText:"Synthetic bride"}).first();
    await visible.waitFor({state:"attached"});
    await ctx.clearCookies();
    await page.evaluate(()=>{
      const now=Date.now();
      Date.now=()=>now+86400000;
      window.dispatchEvent(new Event("focus"));
    });
    await visible.waitFor({state:"detached"});
    console.log("expired token without refresh cookie removed profile");
  }finally{await browser.close();}
});
