import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import test from "node:test";
import { chromium } from "playwright";

const output=process.env.KUNDALI_ANALYTICS_OUTPUT;
const web="http://127.0.0.1:3271";
const api="http://127.0.0.1:8471";

test("V2-I retained fixture, roles, daily export and bilingual reflow",{skip:!output,timeout:420000},async()=>{
  assert.match(output,/^D:[/\\]/i);
  const password=readFileSync(0,"utf8").trim();
  const browser=await chromium.launch({args:["--no-proxy-server"]});
  const errors=[];
  try {
    for(const role of ["admin","astrologer"]) {
      const admin=role==="admin";
      const page=await browser.newPage({viewport:{width:1440,height:1000},reducedMotion:"reduce"});
      page.on("pageerror",e=>errors.push(e.name));
      page.on("response",r=>{if(r.status()>=400) console.log(new URL(r.url()).pathname,r.status());});
      await page.route("**/*",r=>[api,web].includes(new URL(r.request().url()).origin)?r.continue():r.abort());
      page.setDefaultTimeout(120000);
      await page.goto(web+"/login",{waitUntil:"commit"});
      await page.locator("#login-email").fill("demo-"+role+"@example.com");
      await page.locator("#login-password").fill(password);
      await page.locator("#login-password").press("Enter");
      await page.waitForURL(url=>url.pathname==="/"+role,{waitUntil:"commit"});
      console.log(role);
      await page.getByRole("button",{name:admin?"Business analytics":"Appointment insights",exact:true}).click();
      const view=page.locator(".insights");
      const metric=k=>view.locator('[data-metric="'+k+'"]').first().innerText();
      assert.equal(await metric("requests"),admin?"7":"6");
      page.setDefaultTimeout(16000);
      if(admin){
        for(const [key,count] of Object.entries({registered:"9",active:"8",free:"5",purchased:"2",granted:"1",registrations:"6",gross_paisa:"897.00",verified:"3",delivered:"2",attempts:"9",renewals:"1"}))
          assert.equal(await metric(key),count);
        assert.match(await view.innerText(),/57.1% · 4\/7/);
        assert.match(await view.innerText(),/66.7% · 2\/3/);
        const file=join(output,"daily.csv");
        const download=page.waitForEvent("download");
        await view.getByText(/Daily CSV/).click();
        await (await download).saveAs(file);
        const rows=readFileSync(file,"utf8").trim().split("\r\n");
        assert.equal(rows.length,31);
        assert.equal(rows.shift(),"synthetic_day_asia_kathmandu,registrations,attempts,verified,gross_paisa,new_periods,renewals,requests");
        const totals=Array(7).fill(0);
        for(const row of rows){
          assert.match(row,/^\d{4}-\d\d-\d\d(,\d+){7}$/);
          row.split(",").slice(1).forEach((n,i)=>totals[i]+=Number(n));
        }
        assert.deepEqual(totals,[6,9,3,89700,1,1,7]);
        await view.locator("#series").selectOption("gross_paisa");
      } else {
        assert.doesNotMatch(await view.innerText(),/NPR|CSV|Billing/);
        assert.match(await view.innerText(),/50% · 3\/6/);
      }
      await view.locator("summary").click();
      assert.equal(await view.locator("details tr").count(),30);
      await view.locator("summary").click();
      for(const lang of ["en","ne"]) {
        if(lang==="ne") await page.locator("button[lang=ne]").first().click();
        await page.locator(".insights[lang="+lang+"] article").first().waitFor();
        for(const width of [1440,1280,820,768,390,320]){
          await page.setViewportSize({width,height:1000});
          await page.evaluate(()=>document.fonts.ready.then(()=>true));
          const label=role+"-"+lang+"-"+width;
          await page.screenshot({path:join(output,label+".png"),fullPage:true,style:"nextjs-portal{display:none!important}"});
          assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),label);
          assert.ok(await view.evaluate(el=>el.scrollWidth<=el.clientWidth+1),label);
          if(admin) assert.ok(await view.locator("thead th:not(:first-child)").evaluateAll(
            cells=>cells.every(cell=>cell.scrollWidth<=cell.clientWidth+1)),label);
          console.log(label);
        }
      }
      if(admin){
        await view.locator("#period").selectOption("custom");
        await view.locator("#start").fill("2020-01-01");
        await view.locator("#end").fill("2020-01-02");
        await view.locator("button[type=submit]").click();
        await view.getByText(/यस सूचकको अभिलेख छैन/).waitFor();
        assert.equal(await metric("requests"),"०");
        await page.screenshot({path:join(output,"empty-ne-320.png"),fullPage:true,style:"nextjs-portal{display:none!important}"});
        await view.locator("#end").fill("2021-01-01");
        await view.locator("button[type=submit]").click();
        await view.getByRole("alert").waitFor();
        assert.equal(await view.locator("article").count(),0);
        await view.locator("#period").selectOption("7");
        await view.locator("button[type=submit]").click();
        await view.locator("article").first().waitFor();
        assert.equal(await view.locator("details tr").count(),7);
      }
      await page.close();
    }
    assert.deepEqual(errors,[]);
  } finally {await browser.close();}
});
