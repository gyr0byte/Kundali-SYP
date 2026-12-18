import assert from "node:assert/strict";
import { readFileSync, mkdirSync } from "node:fs";
import { chromium } from "playwright";

const web = "http://127.0.0.1:3201";
const api = "http://127.0.0.1:8426";
const dialogue = process.argv.includes("--dialogue");
const coverage = process.argv.includes("--coverage");
const colours = process.argv.includes("--colours");
const out = "D:/DevCache/Kundali/v21k2";
mkdirSync(out, {recursive:true});
const password = readFileSync(0, "utf8").trim();
assert.ok(password);
const browser = await chromium.launch({args:["--no-proxy-server"]});
try {
 const languages = process.argv.slice(2).filter(arg => !arg.startsWith("--"));
 assert.ok(languages.length);
 for (const [index,lang] of languages.entries()) {
  if (index) await new Promise(resolve=>setTimeout(resolve,61000));
  const ne = lang === "ne";
  const {groundedChat: chat, userWorkspace: w} = JSON.parse(readFileSync("src/i18n/"+lang+".json"));
  const ctx = await browser.newContext({viewport:{width:ne?390:1440,height:960},reducedMotion:dialogue && !ne ? "no-preference" : "reduce"});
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
    if (!action) assert.equal(r.request().postDataJSON().question,q);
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
  if (colours) {
    const ordinary = ne ? "बुधको बारेमा बताउनुहोस्।" : "What does Mercury represent?";
    const original = await send(ordinary);
    assert.equal(original.outcome,"answered");
    assert.deepEqual(original.parts[0].claim.target,{topic:"planet_general",planet:"Mercury"});
    for (const q of ["What colour is associated with Mercury?", "बुधको परम्परागत रङ के हो?",
      "Budh ko rang ke ho?", "Mercury को रङ के हो?", "What is my lucky color?",
      "मेरो शुभ रङ के हो?", "mero lucky rang ke ho?", "मेरो lucky colour के हो?"]) {
      const answer = await send(q);
      assert.equal(answer.outcome,"unavailable");
      assert.equal(answer.parts.length,1);
      const [part] = answer.parts;
      assert.equal(part.reason,"insufficient_knowledge");
      assert.ok(!part.citation && !part.claim && !part.approved_passage);
      const personal = /lucky|शुभ/.test(q);
      assert.match(part.message,personal ?
        (ne ? /शुभ रङ छान्ने/ : /No colour guarantees luck/) :
        (ne ? /बुधसँग.*स्वीकृत पाठ/ : /approved passage.*Mercury/));
      assert.ok((await turns.last().innerText()).includes(part.message));
    }
    const repeated = await send(ordinary);
    assert.deepEqual(repeated.parts[0].citation,original.parts[0].citation);
    assert.equal(repeated.parts[0].approved_passage,original.parts[0].approved_passage);
    console.log(lang,original.parts[0].citation.citation_id,"general lesson unchanged");
    assert.deepEqual(errors,[]);
    await ctx.close();
    continue;
  }
  if (coverage) {
    for(const q of ["How is my career path?", "Tell me about my education.",
      "What does my Kundali say about relationships?", "What does my Moon sign mean?",
      "Explain my Moon nakshatra", "My Dasha overview", "What is my lucky colour?",
      "Give me a general birth chart overview.", "How is Virgo understood as a sign?",
      "Explain my Venus house"]) {
      const answer=await send(q);
      const visible=await turns.last().innerText();
      if (q.includes("colour")) {
        assert.equal(answer.outcome,"unavailable");
        assert.equal(answer.parts[0].reason,"insufficient_knowledge");
        assert.match(visible,ne?/शुभ रङ/:/No colour guarantees luck/);
        continue;
      }
      if (q.includes("Venus")) {
        assert.equal(answer.outcome,"partial");
        assert.equal(answer.parts[0].claim.target.house,12);
        assert.equal(answer.parts[1].reason,"insufficient_knowledge");
        continue;
      }
      assert.equal(answer.outcome,"answered");
      assert.ok(answer.parts.length);
      for (const part of answer.parts) {
        assert.equal(part.citation.language,lang);
        assert.ok(visible.includes(part.approved_passage));
        console.log(part.citation.citation_id,part.citation.content_sha256);
      }
      if (answer.overview) assert.ok(visible.indexOf(answer.parts[0].approved_passage) <
        visible.indexOf(answer.overview.lines[0]));
    }
    for(const width of [1440,1280,820,768,390,320]) {
      await p.setViewportSize({width,height:800});
      await p.locator(".chat-scroll").evaluate(el=>{el.scrollTop=0;});
      await p.locator(".chat-jump").waitFor({timeout:5000});
      const overlap=await p.evaluate(()=>{
        const rect=s=>document.querySelector(s).getBoundingClientRect();
        const jump=rect(".chat-jump"), view=rect(".chat-scroll");
        return [jump.top<view.bottom,rect(".chat-composer").top<view.bottom];
      });
      console.log(width,overlap);
      assert.deepEqual(overlap,[false,false]);
      await p.locator(".chat-jump").click();
      await p.waitForFunction(()=>!document.querySelector(".chat-jump"));
    }
    assert.deepEqual(errors,[]);
    await ctx.close();
    continue;
  }
  if (dialogue) {
    const shot = name => p.locator(".grounded-chat").screenshot({
      path:out+"/"+name+"-"+lang+".png",style:"nextjs-portal { visibility:hidden }",
    });
    const view = p.locator(".chat-scroll");
    const skip = p.locator(".chat-skip");
    await shot("welcome");
    const career = ne ? "मेरो करियर कस्तो छ?" : "How is my career path?";
    const result = await send(career);
    assert.equal(result.overview.topic.kind,"career");
    assert.equal(result.outcome,"answered");
    assert.equal(result.parts[0].claim.target.house,10);
    assert.equal(result.parts[1].claim.target.planet,"Mercury");
    if (ne) assert.equal(await skip.count(),0);
    else {
      await skip.waitFor({timeout:4000});
      assert.ok(await p.locator("[data-phrase][hidden]").count());
      const initial = await p.locator("[data-phrase]:visible").count();
      await p.waitForFunction(n=>document.querySelectorAll("[data-phrase]:not([hidden])").length>n,initial);
      await skip.click();
    }
    await skip.waitFor({state:"detached"});
    await p.getByText(result.overview.lines[0],{exact:true}).first().waitFor();
    await shot("after");
    await turns.last().locator(".chat-basis summary").first().click();
    await p.getByText(result.overview.method,{exact:true}).waitFor();
    await shot("method");
    assert.equal((await send(ne?"Mero career kasto cha?":"What does my chart say about my career?")).overview.topic.kind,"career");
    await p.waitForFunction(()=>{const e=document.querySelector(".chat-scroll");return e.scrollTop>0 && e.scrollHeight-e.clientHeight-e.scrollTop<4;});
    await view.evaluate(el=>{el.scrollTop=0;});
    await p.locator(".chat-jump").waitFor({timeout:5000});
    await skip.waitFor({state:"detached"});
    assert.equal(await view.evaluate(el=>el.scrollTop),0);
    await p.locator(".chat-jump").click();
    await p.waitForFunction(()=>{const e=document.querySelector(".chat-scroll");return e.scrollHeight-e.clientHeight-e.scrollTop<4;});
    const t=chat.saved;
    const button=name=>p.getByRole("button",{name,exact:true});
    await button(chat.clear).click();
    await button(t.history).click();
    await button(t.new).click();
    const title="Synthetic dialogue "+Date.now();
    await p.locator("#chat-saved-title").fill(title);
    await p.locator("#chat-save-scope").selectOption(id);
    await p.getByRole("checkbox",{name:t.consent,exact:true}).check();
    const creation=p.waitForResponse(r=>r.request().method()==="POST"&&r.url().endsWith("/conversations"));
    await button(t.create).click();
    const created=await creation;
    assert.ok(created.ok(), "Could not create synthetic dialogue: HTTP "+created.status());
    const record=await created.json();
    assert.equal(record.title,title);
    const saved=p.locator(".chat-saved-list button").filter({hasText:title});
    await saved.waitFor();
    await input.fill(career);
    const posted=p.waitForResponse(r=>r.request().method()==="POST"&&r.url().endsWith("/turns"));
    await input.press("Enter");
    const receipt=await posted;
    assert.equal(receipt.status(),200);
    assert.equal((await receipt.json()).turn.response.overview.topic.kind,"career");
    await turns.first().waitFor();
    await p.goto(web+"/user/assistant?lang="+lang);
    await input.waitFor();
    await button(t.history).click();
    await saved.click();
    await turns.first().waitFor();
    assert.equal(await skip.count(),0);
    await p.getByText(career,{exact:true}).first().waitFor();
    await shot("saved");
    // Release only this test's slot in the bounded saved history.
    assert.equal(await p.locator(".chat-saved-current strong").innerText(),title);
    await p.locator(".chat-saved-current").getByRole("button",{name:t.remove,exact:true}).click();
    const removed=p.waitForResponse(r=>r.request().method()==="DELETE"&&r.url().endsWith("/conversations/"+record.id));
    await p.locator(".chat-saved-form").getByRole("button",{name:t.remove,exact:true}).click();
    assert.equal((await removed).status(),204);
    console.log(lang,"career, approved explanations, scrolling and saved replay passed");
  } else if (!ne) {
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
    await turns.last().locator("details.chat-evidence code").first().waitFor();
    await p.locator(".grounded-chat").screenshot({path:out+"/citation.png",style:"nextjs-portal{visibility:hidden}"});
    await capture("/en-conversation.png");
    assert.equal((await send("My Dasha")).kind,"period");
    assert.equal((await send(null,"MD")).outcome,"answered");
  } else {
    const initialHeight = await input.evaluate(el=>el.clientHeight);
    await input.fill("मेरो करियर कस्तो छ?\nमेरो पढाइ कस्तो छ?\nमेरो सम्बन्ध कस्तो छ?");
    assert.ok(await input.evaluate(el=>el.clientHeight)>initialHeight);
    // Hold the real request at the browser while checking the stop control.
    let release, started;
    const intercepted = new Promise(resolve=>{started=resolve;});
    const held = new Promise(resolve=>{release=resolve;});
    const url=api+"/api/v1/chat?format=prototype";
    await p.route(url,async route=>{
      started();
      await held;
      await route.abort();
    },{times:1});
    await input.fill("मेरो करियर कस्तो छ?");
    await input.press("Enter");
    await p.locator(".chat-pending-status").waitFor();
    await intercepted;
    await p.locator(".chat-stop").click();
    release();
    await input.waitFor();
    assert.equal(await p.locator(".chat-stop").count(),0);
    assert.equal(await turns.count(),0);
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
