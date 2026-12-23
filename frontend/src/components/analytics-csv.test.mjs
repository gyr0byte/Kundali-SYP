import assert from "node:assert/strict";
import test from "node:test";
import { dailyCsv } from "./analytics-csv.ts";

test("daily export rejects formula cells and extra rows, and drops unrelated fields",()=>{
  const row={day:"2026-12-23",registrations:1,attempts:3,verified:1,gross_paisa:29900,
    new_periods:1,renewals:0,requests:4,extra:"should never appear"};
  const report={window:{synthetic:true},daily:[row]};
  const csv=dailyCsv(report);
  assert.ok(csv.endsWith("\r\n2026-12-23,1,3,1,29900,1,0,4\r\n"));
  assert.doesNotMatch(csv,/extra|should never appear/);
  for(const cell of ["=1+1","+1","-2","@SUM(1)","\t=1","\r\n=1",1.1,-1,NaN,2**53]){
    for(const column of ["day","requests"])
      assert.throws(()=>dailyCsv({...report,daily:[{...row,[column]:cell}]}));
  }
  assert.throws(()=>dailyCsv({...report,daily:Array(91).fill(row)}));
  assert.throws(()=>dailyCsv({...report,window:{synthetic:false}}));
});
