import { useEffect, useState } from "react";

type Match = {strategy:string;signalDate:string;confirmationDate:string;rsiLevel:number;signalId:string;entryPolicy:string};
type Row = {symbol:string;sector?:string;sectorIndex?:string;status:string;reasons:string[];strategies:string[];rsi?:number;previousRsi?:number;weeklyDate?:string;referenceClose?:number;rs?:Record<string,number|null>;matches?:Match[]};
type Snapshot = {schemaVersion:number;marketDate:string|null;generatedAt:string;ordersEnabled:boolean;mode:string;warnings:string[];rows:Row[]};
type Horizon={status:string;deadline:string;targets:Record<string,{status:string;date?:string;calendarDays?:number}>;lastReturnPct?:number|null;minimumIntradayReturnPct?:number|null;firstLaterCloseAtCost?:string|null;firstLaterHighAtCost?:string|null;intradayCoverageComplete:boolean};
type Tracked={symbol:string;confirmationDate:string;entryDate?:string;simulatedEntryPrice?:number;status:string;sixMonths?:Horizon;oneYear?:Horizon};
type Ledger={marketDate:string|null;status:string;ordersEnabled:boolean;tracked:Tracked[]};
const fmt=(v?:number|null)=>v==null||!Number.isFinite(v)?"—":v.toFixed(2);
const names:Record<string,string>={RSI30_RS5_RS20_RS60:"RSI 30 + RS5 + RS20 + RS60 (experimental)",RSI35_RS5_RS20_RS60:"RSI 35 + RS5 + RS20 + RS60 (experimental)",RSI30_WATCH:"Weekly RSI 30 (watch)",RSI30_RS20:"RSI 30 + RS20",RSI30_RS5_RS20:"RSI 30 + RS5 + RS20",RSI30_RS20_RS60:"RSI 30 + RS20 + RS60",RSI_SUPPORT_SC_RS20:"RSI + monthly support + short covering + RS20",RSI35_WATCH:"Weekly RSI 35 (watch · experimental)",RSI35_RS20:"RSI 35 + RS20 (experimental)",RSI35_RS5_RS20:"RSI 35 + RS5 + RS20 (experimental)",RSI35_RS20_RS60:"RSI 35 + RS20 + RS60 (experimental)",RSI35_SUPPORT_SC_RS20:"RSI 35 + monthly support + short covering + RS20 (experimental)"};

export default function PositionalRsiPro(){
  const [data,setData]=useState<Snapshot|null>(null);
  const [error,setError]=useState("");
  const [ledger,setLedger]=useState<Ledger|null>(null);
  const [ledgerError,setLedgerError]=useState("");
  const [filter,setFilter]=useState("ALL");
  const [family,setFamily]=useState("ALL");
  useEffect(()=>{
    let active=true;
    fetch("data/positional-rsi-latest.json",{cache:"no-store"})
      .then(r=>{if(!r.ok)throw new Error("Scanner snapshot unavailable");return r.json();})
      .then((s:Snapshot)=>{if(!Array.isArray(s.rows)||s.schemaVersion!==1||s.ordersEnabled!==false)throw new Error("Invalid or unsafe scanner snapshot");if(active)setData(s);})
      .catch(e=>{if(active)setError(String(e.message||e));});
    fetch("data/positional-rsi-ledger.json",{cache:"no-store"})
      .then(r=>{if(!r.ok)throw new Error("Ledger unavailable");return r.json();})
      .then((s:Ledger)=>{if(s.ordersEnabled!==false||!Array.isArray(s.tracked))throw new Error("Invalid ledger");if(active)setLedger(s);})
      .catch(e=>{if(active)setLedgerError(String(e.message||e));});
    return ()=>{active=false;};
  },[]);
  const rows=data?.rows??[];
  const familyMatch=(r:Row)=>family==="ALL"||r.strategies.some(s=>family==="35"?s.startsWith("RSI35_"):s.startsWith("RSI30_")||s==="RSI_SUPPORT_SC_RS20");
  const visible=rows.filter(r=>(filter==="ALL"||r.status===filter)&&familyMatch(r));
  return <section className="panel">
    <p className="eyebrow">POSITIONAL RESEARCH · NSE EOD · ORDERS OFF</p>
    <h2>Positional RSI Pro</h2>
    <p className="muted">Completed weekly Wilder RSI(14), separate downward crossing thresholds 30 and 35. RSI 35 is experimental; no validated accuracy or alert authorization. Sector relative strength measures the percentage change in the sector index divided by NIFTY 50 over 5, 20 or 60 sessions. Research setups only; no assumed fill.</p>
    <div className="notice" role="status">{error||(!data?"Loading scanner…":`Market date: ${data.marketDate??"unavailable"} · ${rows.filter(r=>r.status==="SETUP").length} setups · ${rows.filter(r=>r.status==="BLOCKED").length} blocked · generated ${data.generatedAt}`)}</div>
    {data?.warnings.map(w=><p key={w}>{w}</p>)}
    <label>Filter<select value={filter} onChange={e=>setFilter(e.target.value)}><option value="ALL">All constituents</option><option value="SETUP">Setups</option><option value="WATCH">Watch</option><option value="BLOCKED">Blocked</option><option value="PARTIAL">Partial data</option></select></label>
    <label>Strategy family<select value={family} onChange={e=>setFamily(e.target.value)}><option value="ALL">All</option><option value="30">Legacy RSI 30 / support</option><option value="35">RSI 35 experimental</option></select></label>
    <div className="table-wrap"><table><thead><tr><th>Stock</th><th>Sector index</th><th>Week ended</th><th>Previous RSI</th><th>RSI</th><th>RS5 pp</th><th>RS20 pp</th><th>RS60 pp</th><th>EOD close</th><th>Matched engines / signal</th><th>Data status</th></tr></thead>
    <tbody>{visible.map(r=><tr key={r.symbol}><td>{r.symbol}</td><td>{r.sectorIndex??r.sector??"—"}</td><td>{r.weeklyDate??"—"}</td><td>{fmt(r.previousRsi)}</td><td>{fmt(r.rsi)}</td><td>{fmt(r.rs?.["5"])}</td><td>{fmt(r.rs?.["20"])}</td><td>{fmt(r.rs?.["60"])}</td><td>{fmt(r.referenceClose)}</td><td>{r.matches?.map(m=><div key={m.signalId}>{names[m.strategy]??m.strategy} · RSI {m.rsiLevel} · {m.signalDate} · next open unfilled</div>)??"—"}</td><td>{r.status} {r.reasons.join("; ")}</td></tr>)}</tbody></table></div>
    <h3>Forward research tracking — simulated entries</h3>
    <p className="muted">Not executed trades. Gross price returns; no charges or dividends. Only signals recorded by the forward research snapshot are tracked; no live activation.</p>
    <div className="notice" role="status">{ledgerError||(!ledger?"Loading tracking…":ledger.marketDate!==data?.marketDate?"Ledger / scanner date mismatch":ledger.status)}</div>
    {ledger?.marketDate===data?.marketDate&&ledger?.status==="RESEARCH_ONLY"&&<div className="table-wrap"><table><thead><tr><th>Stock</th><th>Confirmation</th><th>Entry date</th><th>Simulated open</th><th>Status</th><th>6m targets 10/20/30</th><th>365d targets 10/20/30</th><th>365d last return %</th><th>Cost recovery close / high</th><th>Min intraday return %</th></tr></thead><tbody>
    {ledger.tracked.map(t=><tr key={t.symbol+":"+t.confirmationDate}><td>{t.symbol}</td><td>{t.confirmationDate}</td><td>{t.entryDate??"—"}</td><td>{fmt(t.simulatedEntryPrice)}</td><td>{t.status}</td>{[t.sixMonths,t.oneYear].map((h,i)=><td key={i}>{h?[10,20,30].map(n=>{const a=h.targets[String(n)];return <div key={n}>{n}%: {a?.status??"—"} {a?.calendarDays!=null?`(${a.calendarDays}d)`:""}</div>}):"—"}</td>)}<td>{fmt(t.oneYear?.lastReturnPct)}</td><td>{t.oneYear?.firstLaterCloseAtCost??"—"} / {t.oneYear?.firstLaterHighAtCost??"—"} {t.oneYear&&!t.oneYear.intradayCoverageComplete?"(partial OHLC)":""}</td><td>{fmt(t.oneYear?.minimumIntradayReturnPct)}</td></tr>)}
    </tbody></table></div>}
    <p className="muted">No auto orders, broker integration or Telegram delivery. Missing entry prices remain unfilled in the research ledger.</p>
  </section>;
}
