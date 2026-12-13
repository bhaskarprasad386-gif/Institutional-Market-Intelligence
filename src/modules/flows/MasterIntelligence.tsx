import { useEffect, useState } from "react";

type Watch = { symbol:string; sector:string; base_rank:number|null; status:string; reasons:string[];
  sector_persistence:string; technical_status:string; fundamental_status:string; breakout_quality_status:string; ownership_status:string };
type Bundle = { day:string; observed:string; readiness:string; warnings:string[]; rows:Watch[]; matched:boolean; universe:number };
type Outcome = { counts:Record<string,number>; mean_net_pct:number|null; positive_pct:number|null; mean_mae_pct:number|null; invalidation_breach_pct:number|null };
type OutcomeReport = { asof:string; captured_sessions:number; candidates:number; horizons:Record<string,Outcome> };
const human=(s:string)=>s.replaceAll("_"," ");
const fmt=(x:number|null|undefined)=>typeof x==="number"&&Number.isFinite(x)?x.toFixed(2)+"%":"—";
function obj(v:unknown):Record<string,unknown> {
  if (!v || typeof v!=="object" || Array.isArray(v)) throw new Error("Invalid snapshot object");
  return v as Record<string,unknown>;
}
function str(v:unknown):string { if(typeof v!=="string")throw new Error("Invalid snapshot field");return v; }
function strings(v:unknown):string[] {if(!Array.isArray(v)||v.some(x=>typeof x!=="string"))throw new Error("Invalid diagnostics");return v;}
async function read(name:string,signal:AbortSignal,hash?:string) {
  const response=await fetch("data/"+name,{signal,cache:"no-store"});
  if(!response.ok)throw new Error(name+" unavailable");
  const bytes=await response.arrayBuffer();
  if(bytes.byteLength>20_000_000)throw new Error("Snapshot exceeds size budget");
  if(hash!==undefined){
    if(!/^[a-f0-9]{64}$/.test(hash)||!globalThis.crypto?.subtle)throw new Error("Source hash verification unavailable");
    const actual=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),x=>x.toString(16).padStart(2,"0")).join("");
    if(actual!==hash)throw new Error("Source hash mismatch: "+name);
  }
  return obj(JSON.parse(new TextDecoder().decode(bytes)));
}
async function load(signal:AbortSignal):Promise<Bundle> {
  const m=await read("sector-eod-readiness.json",signal);
  const readiness=str(m.status);
  if(!["RESEARCH_READY","DEGRADED_RESEARCH"].includes(readiness))throw new Error("EOD bundle "+human(readiness));
  const hashes=obj(m.hashes);
  const [s,c]=await Promise.all(["sector-rotation-latest.json","sector-catalysts-latest.json"].map(n=>read(n,signal,str(hashes[n]))));
  const a=obj(c.master_selection), day=str(m.market_date), key=str(s.membership_key);
  if(!/^\d{4}-\d{2}-\d{2}$/.test(day)||!key||s.market_date!==day||a.market_date!==day||a.membership_key!==key||
      a.production_certified!==false||!["RESEARCH_ONLY","UNMATCHED_EOD_BUNDLE"].includes(str(a.status)))throw new Error("Master date, cohort or research-only status mismatch");
  const observed=str(a.asof),ready=str(m.observed_at);
  if(!Number.isFinite(Date.parse(observed))||!Number.isFinite(Date.parse(ready))||Date.parse(observed)>Date.parse(ready))throw new Error("Observation order mismatch");
  const matched=a.status==="RESEARCH_ONLY";
  const rows:Watch[]=[];const seen=new Set<string>();
  for(const [sector,items] of Object.entries(obj(a.sectors))){
    if(!Array.isArray(items))throw new Error("Invalid shortlist rows");
    const members=strings(obj(obj(s.sectors)[sector]).symbols);
    for(const value of items){
      const r=obj(value),symbol=str(r.symbol),status=str(r.status);
      if(seen.has(symbol)||!members.includes(symbol)||r.production_eligible!==false||!["MASTER_RESEARCH_WATCH","WATCH_ONLY","CONFLICT"].includes(status)||
        (status==="MASTER_RESEARCH_WATCH"&&!matched))throw new Error("Invalid or duplicate shortlist identity");
      seen.add(symbol);
      rows.push({symbol,sector,status,base_rank:typeof r.base_rank==="number"&&Number.isInteger(r.base_rank)?r.base_rank:null,
        reasons:strings(r.reasons),sector_persistence:str(r.sector_persistence),technical_status:str(r.technical_status),
        fundamental_status:str(r.fundamental_status),breakout_quality_status:str(r.breakout_quality_status),ownership_status:str(r.ownership_status)});
    }
  }
  return {day,observed,readiness,warnings:strings(m.warnings),rows,matched,universe:typeof m.stock_universe==="number"?m.stock_universe:0};
}
async function outcomes(signal:AbortSignal):Promise<OutcomeReport>{
  const r=await read("positional-candidate-outcomes.json",signal);
  if(r.production_certified!==false||r.status!=="PROSPECTIVE_RESEARCH_ONLY"||typeof r.captured_sessions!=="number"||typeof r.candidates!=="number")throw new Error("Invalid outcome report");
  const asof=str(r.asof);if(!Number.isFinite(Date.parse(asof)))throw new Error("Invalid outcome date");
  const result:Record<string,Outcome>={};
  for(const h of ["1","3","5","10","15"]){
    const x=obj(obj(r.horizons)[h]);const counts:Record<string,number>={};
    for(const [k,v] of Object.entries(obj(x.counts))){
      if(typeof v!=="number"||!Number.isInteger(v)||v<0)throw new Error("Invalid outcome count");
      counts[k]=v;
    }
    const metric=(v:unknown)=>typeof v==="number"&&Number.isFinite(v)?v:null;
    result[h]={counts,mean_net_pct:metric(x.mean_net_pct),positive_pct:metric(x.positive_pct),mean_mae_pct:metric(x.mean_mae_pct),invalidation_breach_pct:metric(x.invalidation_breach_pct)};
  }
  return {asof,captured_sessions:r.captured_sessions,candidates:r.candidates,horizons:result};
}
export default function MasterIntelligence(){
  const [bundle,setBundle]=useState<Bundle|null>(null),[error,setError]=useState("Loading verified EOD bundle…");
  const [report,setReport]=useState<OutcomeReport|null>(null),[reportStatus,setReportStatus]=useState("Checking prospective report…");
  const [refresh,setRefresh]=useState(0),[filter,setFilter]=useState("ALL"),[query,setQuery]=useState("");
  useEffect(()=>{
    const c=new AbortController();
    setBundle(null);setError("Loading verified EOD bundle…");setReport(null);setReportStatus("Checking prospective report…");
    load(c.signal).then(v=>{if(!c.signal.aborted){setBundle(v);setError("");}}).catch(e=>{if(!c.signal.aborted)setError(e instanceof Error?e.message:"Bundle unavailable");});
    outcomes(c.signal).then(v=>{if(!c.signal.aborted){setReport(v);setReportStatus("");}}).catch(()=>{if(!c.signal.aborted)setReportStatus("Prospective report unavailable or archival not enabled.");});
    return ()=>c.abort();
  },[refresh]);
  const rows=bundle?.rows??[];
  const visible=rows.filter(r=>(filter==="ALL"||r.status===filter)&& (r.symbol+" "+r.sector).toLowerCase().includes(query.trim().toLowerCase()))
    .sort((a,b)=>Number(b.status==="MASTER_RESEARCH_WATCH")-Number(a.status==="MASTER_RESEARCH_WATCH")||a.sector.localeCompare(b.sector)||(a.base_rank??9999)-(b.base_rank??9999)||a.symbol.localeCompare(b.symbol));
  const cards=[["Qualified research watches","MASTER_RESEARCH_WATCH"],["Unconfirmed","WATCH_ONLY"],["Conflicts","CONFLICT"]];
  return <section className="panel">
    <p className="eyebrow">MASTER INTELLIGENCE · POSITIONAL STOCKS · EOD</p>
    <h2>Master Stock Research Dashboard</h2>
    <p className="muted">10–15 session research horizon. No orders, no calibrated probabilities, no production certification. Private ownership evidence is evaluated separately.</p>
    <button type="button" onClick={()=>setRefresh(x=>x+1)}>Refresh verified snapshots</button>
    <div role="status" className="notice">{error|| (bundle?.matched?"Hash-matched research bundle":"Hash-matched files; master evidence unconfirmed")} · Market date: {bundle?.day??"—"}</div>
    {bundle&&<><p className="muted">Observed: {bundle.observed} · Publication: {human(bundle.readiness)} · Futures universe: {bundle.universe} · Ranked coverage: {rows.length}. Snapshot is EOD, not live.</p>
    {bundle.warnings.length>0&&<details><summary>Source degradation · {bundle.warnings.length} warnings</summary><ul>{bundle.warnings.map((w,i)=><li key={i}>{human(w)}</li>)}</ul></details>}
    <div style={{display:"grid",gridTemplateColumns:"repeat(auto-fit,minmax(150px,1fr))",gap:12,margin:"16px 0"}}>
      {cards.map(([label,key])=><button type="button" key={key} aria-pressed={filter===key} onClick={()=>setFilter(x=>x===key?"ALL":key)} style={{textAlign:"left",padding:14,border:"1px solid #64748b",borderRadius:8,background:"transparent",color:"inherit"}}><small>{label}</small><div style={{fontSize:26,fontWeight:700}}>{rows.filter(r=>r.status===key).length}</div></button>)}
    </div>
    <div className="form-grid"><label>Stock / sector<input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Search symbol or sector"/></label><label>Evidence filter<select value={filter} onChange={e=>setFilter(e.target.value)}><option value="ALL">All statuses</option>{cards.map(([label,key])=><option key={key} value={key}>{label}</option>)}</select></label></div>
    <p className="muted">{visible.length} of {rows.length} ranked stocks · Rank is within sector, not a universal confidence score.</p>
    {!visible.length?<p>{rows.length?"No stocks match the filter.":"No ranked stocks in this validated snapshot; no positive signal inferred."}</p>:<div className="table-wrap"><table><thead><tr><th>Stock / sector</th><th>Research state</th><th>Sector persistence</th><th>Rollover / options</th><th>Fundamentals</th><th>Breakout quality</th><th>Ownership</th><th>Diagnostics</th></tr></thead><tbody>{visible.map(r=><tr key={r.symbol}><td><strong>{r.symbol}</strong><br/><small>{r.sector} · rank {r.base_rank??"—"}</small></td><td>{human(r.status)}</td><td>{human(r.sector_persistence)}</td><td>{human(r.technical_status)}</td><td>{human(r.fundamental_status)}</td><td>{human(r.breakout_quality_status)}</td><td>{human(r.ownership_status)}</td><td>{r.reasons.length?<details><summary>{r.reasons.length} reasons</summary><ul>{r.reasons.map((x,i)=><li key={i}>{human(x)}</li>)}</ul></details>:"Public research gates passed; private review required"}</td></tr>)}</tbody></table></div>}
    </>}
    <h3>Prospective performance audit</h3>
    <p className="muted">Independent published aggregate report (not part of the EOD manifest). Next-session close proxy, not actual trading performance.</p>
    {reportStatus&&<p role="status">{reportStatus}</p>}
    {report&&<><p>As of {report.asof} · {report.captured_sessions} captured sessions · {report.candidates} candidate observations</p><div className="table-wrap"><table><thead><tr><th>Horizon</th><th>Matured</th><th>Other states</th><th>Mean net</th><th>Positive</th><th>Mean adverse</th><th>Invalidation breach</th></tr></thead><tbody>{["1","3","5","10","15"].map(h=>{const x=report.horizons[h];return <tr key={h}><td>{h} sessions</td><td>{x.counts.MATURED??0}</td><td>{Object.entries(x.counts).filter(([k])=>k!=="MATURED").map(([k,v])=>human(k)+": "+v).join(" · ")||"—"}</td><td>{fmt(x.mean_net_pct)}</td><td>{fmt(x.positive_pct)}</td><td>{fmt(x.mean_mae_pct)}</td><td>{fmt(x.invalidation_breach_pct)}</td></tr>})}</tbody></table></div></>}
  </section>;
}
