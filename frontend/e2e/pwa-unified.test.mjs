import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {createServer} from "node:http";
import test from "node:test";
import {join} from "node:path";
import {chromium} from "playwright";

const output=process.env.KUNDALI_UNIFIED_OUTPUT;
const web="http://127.0.0.1:3271";
test("manifest, public cache, keyboard, offline navigation and update", {skip:!output,timeout:180000},async()=>{
  const browser=await chromium.launch({args:["--no-proxy-server"]});
  try {
    const context=await browser.newContext({viewport:{width:390,height:844},reducedMotion:"reduce"});
    const p=await context.newPage();
    await p.goto(web+"/login",{waitUntil:"domcontentloaded",timeout:90000});
    await p.waitForFunction(()=>navigator.serviceWorker.controller);
    const cdp=await context.newCDPSession(p);
    const {installabilityErrors}=await cdp.send("Page.getInstallabilityErrors");
    assert.deepEqual(installabilityErrors,[]);
    const manifest=await p.evaluate(()=>fetch("/manifest.webmanifest").then(r=>r.json()));
    assert.equal(manifest.display,"standalone");
    assert.equal(manifest.icons.filter(i=>i.purpose==="maskable").length,1);
    const keys=await p.evaluate(async()=> (await Promise.all((await caches.keys()).map(async name=>
      (await (await caches.open(name)).keys()).map(r=>new URL(r.url).pathname)))).flat());
    assert.deepEqual(keys.sort(),[...manifest.icons.map(i=>i.src),"/offline.html"].sort());
    console.log("public cache",keys);
    await p.locator("#login-email").focus();
    await p.keyboard.press("Tab");
    assert.ok(await p.locator("#login-password").evaluate(e=>e===document.activeElement));
    await p.keyboard.press("Shift+Tab");
    assert.ok(await p.locator("#login-email").evaluate(e=>e===document.activeElement));
    await p.evaluate(async()=>{const r=await navigator.serviceWorker.ready;await r.update()});
    await context.setOffline(true);
    await p.waitForFunction(()=>!navigator.onLine);
    // Chromium can apply offline emulation to the page before the worker.
    const worker=context.serviceWorkers().find(w=>w.url()===web+"/sw.js");
    assert.ok(worker);
    await worker.evaluate(async()=>{
      const deadline=performance.now()+10000;
      while(performance.now()<deadline){
        try{
          await fetch("/manifest.webmanifest",{cache:"no-store",credentials:"omit"});
        }catch(error){
          if(error instanceof TypeError)return;
          throw error;
        }
        await new Promise(resolve=>setTimeout(resolve,100));
      }
      throw new Error("Service worker still has network access");
    });
    const result=await p.goto(web+"/user",{waitUntil:"domcontentloaded"});
    assert.ok(result.fromServiceWorker());
    assert.equal(await p.title(),"Kundali | Offline");
    await p.getByText("You're offline").waitFor();
    await p.locator("img").evaluate(img=>img.decode());
    await p.screenshot({path:join(output,"offline.png")});
    assert.equal(await p.evaluate(()=>fetch("/api/auth/refresh",{method:"POST"}).then(()=>true,()=>false)),false);
    await context.setOffline(false);
    await p.goto(web+"/login");
    await p.locator("#login-email").waitFor();
    console.log("online",await p.evaluate(()=>performance.getEntriesByType("navigation").map(e=>[e.domContentLoadedEventEnd,e.transferSize])));
  }finally{await browser.close()}
});

test("worker waits for clients and retires only its older public cache",{skip:!output,timeout:60000},async()=>{
  let update=false;
  const source=readFileSync("public/sw.js","utf8");
  const assets=new Set(["/offline.html","/brand/app-192.png","/brand/app-512.png","/brand/mask-512.png"]);
  const server=createServer((req,res)=>{
    if(req.url==="/sw.js"){
      res.setHeader("Content-Type","application/javascript");
      res.end(update?source.replace('prefix + "v2"','prefix + "test-next"'):source);
    }else if(assets.has(req.url))res.end(readFileSync("public"+req.url));
    else{
      res.setHeader("Content-Type","text/html");
      res.end("<title>Public test page</title>");
    }
  });
  const browser=await chromium.launch({args:["--no-proxy-server"]});
  try{
    await new Promise(resolve=>server.listen(0,"127.0.0.1",resolve));
    const root="http://127.0.0.1:"+server.address().port;
    const context=await browser.newContext();
    const page=await context.newPage();
    await page.goto(root);
    await page.evaluate(async()=>{
      await caches.open("other");
      await navigator.serviceWorker.register("/sw.js",{updateViaCache:"none"});
    });
    await page.waitForFunction(()=>navigator.serviceWorker.controller);
    update=true;
    await page.evaluate(async()=>{await (await navigator.serviceWorker.ready).update()});
    await page.waitForFunction(async()=>!!(await navigator.serviceWorker.ready).waiting);
    assert.equal((await page.evaluate(()=>caches.keys())).length,3);
    await page.close();
    const next=await context.newPage();
    await next.goto(root);
    await next.waitForFunction(async()=> (await caches.keys()).length===2);
    assert.deepEqual((await next.evaluate(()=>caches.keys())).sort(),["kundali-public-test-next","other"]);
  }finally{
    server.close();
    await browser.close();
  }
});
