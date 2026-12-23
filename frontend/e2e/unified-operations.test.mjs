import assert from "node:assert/strict";
import {readFileSync} from "node:fs";

import test from "node:test";


const output=process.env.KUNDALI_UNIFIED_OUTPUT;
const web="http://127.0.0.1:3271";
const api="http://127.0.0.1:8471/api/v1";
test("V2-K renewal, privileges, race, export and erasure",{skip:!output,timeout:480000},async()=>{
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

  const authenticate=async email=>(await request(null,"/auth/login",{email,password:passwords.user})).access_token;
  const owner=await authenticate(paid[0].email);
  const sender=await authenticate("demo-user@example.com");
  const practitioner=(await request(null,"/auth/login",{
    email:"demo-astrologer@example.com",password:passwords.astrologer
  })).access_token;
  const profile=(await request(owner,"/profiles")).items[0];
  const {snapshot_id}=(await request(owner,"/charts?profile_id="+profile.id)).items[0];
  const path="/charts/"+snapshot_id;
  await request(owner,"/transits/upcoming?planets=moon");
  await request(owner,path+"/transits");
  await request(sender,path+"/transits",null,"GET",404);
  console.log("upcoming and owned transit overlay OK");
  const {house}=(await request(owner,path)).chart.facts.find(f=>f.id==="f_moon");
  const {review_id}=await request(owner,"/reviews",{
    consent_granted:true,submission_reason:"user_requested",language:"en",snapshot_id,
    claim:{kind:"chart_fact",fact_id:"f_moon",target:{topic:"planet_in_house",planet:"Moon",house},certainty:"exact"}
  });
  const review="/review/"+review_id;
  await request(practitioner,review,null,"GET",404);
  assert.equal((await request(practitioner,review+"/claim",{})).evidence_available,true);
  await request(practitioner,review+"/release",{});
  await request(owner,"/reviews/"+review_id+"/withdraw-consent",{});
  await request(practitioner,review,null,"GET",404);
  console.log("review claim, release and consent withdrawal OK");
  await request(admin,"/admin/knowledge/contributions");
  const [listing]=(await request(practitioner,"/marketplace")).listings;
  const starts=new Date(Date.now()+5*86400000).toISOString();
  const {revision}=listing;
  await request(practitioner,"/marketplace/slots",{service:listing.services[0].id,revision,starts});
  const [updated]=(await request(owner,"/marketplace")).listings;
  const slot=updated.slots.find(s=>Date.parse(s.starts)===Date.parse(starts)).id;
  const raceStart=performance.now();
  const attempts=await Promise.all([sender,owner].map(async token=>{
    const response=await fetch(api+"/marketplace/appointments",{method:"POST",redirect:"error",
      headers:{Origin:web,"Content-Type":"application/json",Authorization:"Bearer "+token},
      body:JSON.stringify({slot,revision,request_id:crypto.randomUUID()})});
    return {token,status:response.status,id:response.ok?(await response.json()).id:null};
  }));
  console.log("two competing requests ms",Math.round(performance.now()-raceStart));
  assert.deepEqual(attempts.map(a=>a.status).sort(),[200,409]);
  const winner=attempts.find(a=>a.id);
  await request(winner.token,"/marketplace/appointments/"+winner.id,{action:"cancelled"});
  const grantPath="/admin/subscriptions/"+(await request(sender,"/me")).id;
  const before=await request(admin,grantPath);
  const grant=await request(admin,grantPath,{days:5,revision:before.revision});
  assert.equal(grant.plan,"plus");
  await request(admin,grantPath,{days:null,revision:before.revision},"POST",409);
  await request(admin,grantPath,{days:null,revision:grant.revision});
  const first=(await request(owner,"/billing")).orders[0];
  const {order}=await request(owner,"/billing",{request_id:crypto.randomUUID(),provider:"mock",scenario:"completed"});
  const start=performance.now();
  const results=await Promise.all([1,2,3].map(()=>request(owner,"/billing/"+order.id+"/verify",{})));
  assert.equal(new Set(results.map(r=>r.receipt)).size,1);
  assert.equal(results[0].start,first.end);
  console.log("3 concurrent verifications ms",Math.round(performance.now()-start));
  const orders=(await request(owner,"/billing")).orders;
  assert.equal(orders.filter(x=>x.id===order.id).length,1);
  const stats=await request(admin,"/analytics/business");
  console.log(JSON.stringify(stats.summary));
  assert.equal(stats.summary.renewals,orders.length-1);
  assert.equal(stats.summary.gross_paisa,orders.reduce((a,b)=>a+b.amount,0));
  const visitor=crypto.randomUUID()+"@example.com";
  await request(null,"/auth/register",{email:visitor,password:passwords.user});
  const erased=await authenticate(visitor);
  await request(erased,"/profiles",{label:"Erasure fixture",input_calendar:"AD",entered_date:"2001-04-05",
    time_certainty:"exact",time_local:"12:00",latitude:27.7,longitude:85.3,place_name:"Synthetic",timezone:"Asia/Kathmandu"});
  assert.equal((await request(erased,"/me/export")).birth_profiles.length,1);
  await request(erased,"/me",{password:passwords.user,confirm:true},"DELETE",204);
  await request(erased,"/me/export",null,"GET",401);
  await request(null,"/auth/login",{email:visitor,password:passwords.user},"POST",401);
  console.log("erasure and login denial OK");
});
