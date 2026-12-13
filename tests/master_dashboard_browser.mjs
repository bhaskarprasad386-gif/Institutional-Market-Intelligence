// Browser smoke test for the built app, with synthetic intercepted EOD data.
// No external data or private records are used.
import { chromium } from "playwright";
import { createHash } from "node:crypto";
import assert from "node:assert/strict";
import * as XLSX from "xlsx";
const day="2026-12-11",key="a".repeat(64),asof=day+"T13:00:00Z";
const sector={market_date:day,membership_key:key,sectors:{TECH:{symbols:["TESTA","TESTB"]}}};
const row=(symbol,status)=>({symbol,base_rank:1,status,reasons:status==="WATCH_ONLY"?["MISSING_OHLC"]:[],
  sector_persistence:"EARLY_ROTATION_WATCH",technical_status:"ROLLOVER_OPTIONS_RESEARCH_WATCH",
  fundamental_status:"MULTI_LAYER_RESEARCH_WATCH",breakout_quality_status:status==="WATCH_ONLY"?"MISSING":"PASS",
  ownership_status:"PRIVATE_OVERLAY_REQUIRED",production_eligible:false});
const catalyst={master_selection:{market_date:day,membership_key:key,asof,status:"RESEARCH_ONLY",production_certified:false,
  sectors:{TECH:[row("TESTA","MASTER_RESEARCH_WATCH"),row("TESTB","WATCH_ONLY")]}}};
const body=v=>JSON.stringify(v);
const sha=v=>createHash("sha256").update(body(v)).digest("hex");
const manifest={market_date:day,status:"DEGRADED_RESEARCH",observed_at:day+"T13:30:00Z",stock_universe:2,warnings:["TEST_FIXTURE"],
  hashes:{"sector-rotation-latest.json":sha(sector),"sector-catalysts-latest.json":sha(catalyst)}};
const result={asof:day+"T14:00:00Z",status:"PROSPECTIVE_RESEARCH_ONLY",production_certified:false,captured_sessions:1,candidates:1,
  horizons:Object.fromEntries([1,3,5,10,15].map(h=>[h,{counts:{PENDING:1},mean_net_pct:null,positive_pct:null,mean_mae_pct:null,invalidation_breach_pct:null}]))};
const browser=await chromium.launch({headless:true});
try {
  const page=await browser.newPage({viewport:{width:1280,height:800}});
  const errors=[];page.on("pageerror",e=>errors.push(e.message));
  let mode="valid";
  await page.route("**/data/**",async route=>{
    const name=new URL(route.request().url()).pathname.split("/").pop();
    const data={"sector-eod-readiness.json":mode==="blocked"?{...manifest,status:"BLOCKED"}:manifest,
      "sector-rotation-latest.json":sector,
      "sector-catalysts-latest.json":mode==="tampered"?{...catalyst,tampered:true}:catalyst,
      "positional-candidate-outcomes.json":result}[name];
    if(data===undefined||mode==="missing"&&name==="sector-catalysts-latest.json")
      return route.fulfill({status:404,body:"missing"});
    return route.fulfill({status:200,contentType:"application/json",body:body(data)});
  });
  await page.goto("http://127.0.0.1:4173/Institutional-Market-Intelligence/");
  const nav=page.getByRole("button",{name:"Master Stock Intelligence",exact:true});
  if(!await nav.isVisible())await page.getByRole("button",{name:/Workspace Menu/}).click();
  await nav.click();
  await page.getByText("Hash-matched research bundle",{exact:false}).waitFor();
  await page.getByRole("cell",{name:/TESTA/}).waitFor();
  await page.getByRole("cell",{name:/TESTB/}).waitFor();
  await page.getByRole("cell",{name:"15 sessions",exact:true}).waitFor();
  await page.getByLabel("Stock / sector").fill("TESTB");
  assert.equal(await page.getByRole("cell",{name:/TESTA/}).count(),0);
  await page.getByLabel("Stock / sector").fill("");
  await page.getByLabel("Evidence filter").selectOption("MASTER_RESEARCH_WATCH");
  assert.equal(await page.getByRole("cell",{name:/TESTB/}).count(),0);
  await page.getByLabel("Evidence filter").selectOption("ALL");
  for(const [state,message] of [["tampered","Source hash mismatch"],["blocked","EOD bundle BLOCKED"],["missing","sector-catalysts-latest.json unavailable"]]){
    mode=state;
    await page.getByRole("button",{name:"Refresh verified snapshots"}).click();
    await page.getByText(message,{exact:false}).waitFor();
    assert.equal(await page.getByRole("cell",{name:/TESTA|TESTB/}).count(),0);
  }
  mode="valid";
  await page.setViewportSize({width:390,height:844});
  await page.getByRole("button",{name:"Refresh verified snapshots"}).click();
  await page.getByText("Hash-matched research bundle",{exact:false}).waitFor();
  await page.getByRole("cell",{name:/TESTA/}).waitFor();
  // Excel import must run through the real worker on the built app.
  await page.setViewportSize({width:1280,height:800});
  const eod=page.getByRole("button",{name:"Equity EOD Import",exact:true});
  if(!await eod.isVisible())await page.getByRole("button",{name:/Workspace Menu/}).click();
  await eod.click();
  const input=page.locator('input[type="file"]').first();
  for(const bookType of ["xlsx","biff8"]){
    const wb=XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb,XLSX.utils.aoa_to_sheet([["symbol","close"],["TESTWORKBOOK",100]]),"Data");
    const bytes=XLSX.write(wb,{type:"buffer",bookType});
    await input.setInputFiles({name:bookType==="biff8"?"sample.xls":"sample.xlsx",mimeType:"application/octet-stream",buffer:bytes});
    await page.getByRole("cell",{name:"TESTWORKBOOK",exact:true}).waitFor();
  }
  await input.setInputFiles({name:"bad.csv",mimeType:"text/csv",buffer:Buffer.from("__proto__,close\nTEST,100\n")});
  await page.getByText("Unsafe column header.",{exact:false}).waitFor();
  assert.deepEqual(errors,[]);
  console.log("PASS: synthetic desktop/mobile, filter, refresh, hash mismatch, blocked and missing bundle, prospective report");
} finally {await browser.close();}
