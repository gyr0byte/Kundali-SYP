import assert from "node:assert/strict";
import { readFileSync, mkdirSync } from "node:fs";
import { chromium } from "playwright";

const web = "http://127.0.0.1:3201";
const api = "http://127.0.0.1:8426";
const out = "D:/DevCache/Kundali/v21u-browser";
mkdirSync(out, {recursive:true});
const password = readFileSync(0, "utf8").trim();
assert.ok(password);
const browser = await chromium.launch({args:["--no-proxy-server"]});
try {
 const languages = process.argv.slice(2);
 assert.ok(languages.length);
 for (const [index,lang] of languages.entries()) {
  if (index) await new Promise(resolve=>setTimeout(resolve,61000));
  const ne = lang === "ne";
  const {groundedChat: chat, userWorkspace: w} = JSON.parse(readFileSync("src/i18n/"+lang+".json"));
  const ctx = await browser.newContext({viewport:{width:ne?390:1440,height:960},reducedMotion:"reduce"});
  await ctx.route("**/*", r => [api, web].includes(new URL(r.request().url()).origin) ? r.continue() : r.abort());
  const p = await ctx.newPage();
  p.setDefaultTimeout(120000);
  const errors = [];
  const capture = path => p.locator(".chat-thread").screenshot({path:out+path,style:"nextjs-portal { visibility:hidden }"});
  p.on("pageerror", e=>errors.push(e.name));
  p.on("response", r=>{if(r.status()>=400) console.log(new URL(r.url()).pathname,r.status())});
  await p.goto(web+"/login?redirect=%2Fuser");
  await p.locator("#login-email").fill("tier1-viva-user@example.com");
  await p.locator("#login-password").fill(password);
  await p.locator("form button[type=submit]").click();
  await p.waitForURL(u=>u.pathname==="/user");
  await p.goto(web+"/user?lang="+lang);
  await p.locator("#active-profile-select").selectOption({label:"Synthetic Ashwini"});
  const calc=p.waitForResponse(r=>r.request().method()==="POST"&&r.url().endsWith("/chart"));
  await p.getByRole("button",{name:w.calculateChart,exact:true}).click();
  const id=(await calc).headers().location.split("/").at(-1);
  await p.locator("main").getByRole("link",{name:chat.title,exact:true}).click();
  await p.locator("#chat-chart").selectOption(id);
  const input=p.locator("#chat-question"), turns=p.locator(".chat-turn");
  async function send(q,action) {
    const count=await turns.count();
    const reply=p.waitForResponse(r=>r.request().method()==="POST"&&r.url().includes("/chat?"));
    if(action) await p.locator('[data-choice="'+action+'"]').click();
    else {await input.fill(q);await input.press("Enter");}
    const r=await reply;
    assert.equal(r.status(),200);
    assert.ok(r.url().endsWith("format=prototype"));
    const data=await r.json();
    console.log(lang,action||q,data.kind??data.outcome??data.cancelled,data.parts?.map(x=>x.reason||x.claim?.target?.topic));
    assert.equal(data.generation,undefined);
    if(data.kind) {
      await p.locator("[data-choice]").first().waitFor({timeout:5000});
      for (const width of [320,390,768,820,1280,1440,ne?390:1440]) {
        await p.setViewportSize({width,height:960});
        assert.ok(await p.locator(".chat-composer").evaluate(el=>el.scrollWidth<=el.clientWidth+1));
      }
      await p.locator(".chat-composer").screenshot({path:out+"/"+lang+"-"+data.kind+".png"});
    } else if(data.cancelled) {
      await input.waitFor();
      assert.equal(await turns.count(),count);
    } else {
      assert.equal(data.language,lang);
      await turns.nth(count).waitFor({timeout:5000});
      await turns.nth(count).locator(".chat-reply").first().waitFor({timeout:5000});
    }
    return data;
  }
  if (!ne) {
    assert.equal((await send("Which sign is my Moon in?")).parts[0].claim.target.sign,"Aries");
    assert.equal((await send("What about its Nakshatra?")).outcome,"answered");
    assert.equal((await send("Mero kundali ma Chandra kata parcha?")).kind,"placement");
    assert.equal((await send(null,"house")).parts[0].claim.target.house,5);
    const q="Can you interpret the sign my Moon occupies?";
    assert.equal((await send(q)).kind,"confirm");
    assert.ok((await send(null,"cancel")).cancelled);
    assert.equal((await send(q)).kind,"confirm");
    assert.ok((await send(null,"confirm")).parts[0].citation.citation_id);
    await turns.last().locator("details.chat-evidence > summary").first().click();
    await capture("/en-conversation.png");
    assert.equal((await send("My Dasha")).kind,"period");
    assert.equal((await send(null,"MD")).outcome,"answered");
  } else {
    const pair=await send("मेरो चन्द्रमाको राशि र नक्षत्र बुझाउनुहोस्");
    assert.equal(pair.parts.length,2);
    assert.ok(pair.parts.every(x=>x.citation?.citation_id));
    assert.equal((await send("मेरो Venus को house बुझाउनुहोस्")).kind,"confirm");
    const partial=await send(null,"confirm");
    assert.equal(partial.outcome,"partial");
    assert.equal(partial.parts[0].claim.target.house,12);
    assert.equal(partial.parts[1].reason,"insufficient_knowledge");
    const unavailable=await send("D60");
    assert.equal(unavailable.outcome,"unavailable");
    assert.match(unavailable.parts[0].message,/D60/);
    await capture("/ne-conversation.png");
    assert.equal((await send("Where is my Moon?")).kind,"placement");
    assert.ok((await send(null,"edit")).cancelled);
    assert.equal(await input.inputValue(),"Where is my Moon?");
    assert.equal((await send("Mero janma nakshatra ra pada ke ho?")).outcome,"answered");
  }
  assert.deepEqual(errors,[]);
  await ctx.close();
 }
} finally {await browser.close();}
