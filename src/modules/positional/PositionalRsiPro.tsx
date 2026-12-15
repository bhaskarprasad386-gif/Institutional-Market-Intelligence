import { useEffect, useState } from "react";

type Match = {strategy:string;signalDate:string;confirmationDate:string;rsiLevel:number;signalId:string;entryPolicy:string};
type Row = {symbol:string;sector?:string;sectorIndex?:string;status:string;reasons:string[];strategies:string[];rsi?:number;previousRsi?:number;weeklyDate?:string;referenceClose?:number;rs?:Record<string,number|null>;matches?:Match[]};
type Snapshot = {schemaVersion:number;marketDate:string|null;generatedAt:string;ordersEnabled:boolean;mode:string;warnings:string[];rows:Row[]};
const fmt=(v?:number|null)=>v==null||!Number.isFinite(v)?"—":v.toFixed(2);
const names:Record<string,string>={RSI30_WATCH:"Weekly RSI 30 (watch)",RSI30_RS20:"RSI 30 + RS20",RSI30_RS5_RS20:"RSI 30 + RS5 + RS20",RSI30_RS20_RS60:"RSI 30 + RS20 + RS60",RSI_SUPPORT_SC_RS20:"RSI + monthly support + short covering + RS20"};

export default function PositionalRsiPro(){
  const [data,setData]=useState<Snapshot|null>(null);
  const [error,setError]=useState("");
  const [filter,setFilter]=useState("ALL");
  useEffect(()=>{
    let active=true;
    fetch("data/positional-rsi-latest.json",{cache:"no-store"})
      .then(r=>{if(!r.ok)throw new Error("Scanner snapshot unavailable");return r.json();})
      .then((s:Snapshot)=>{if(!Array.isArray(s.rows)||s.schemaVersion!==1||s.ordersEnabled!==false)throw new Error("Invalid or unsafe scanner snapshot");if(active)setData(s);})
      .catch(e=>{if(active)setError(String(e.message||e));});
    return ()=>{active=false;};
  },[]);
  const rows=data?.rows??[];
  return <section className="panel">
    <p className="eyebrow">POSITIONAL RESEARCH · NSE EOD · ORDERS OFF</p>
    <h2>Positional RSI Pro</h2>
    <p className="muted">Completed weekly Wilder RSI(14). Sector relative strength is the sector return minus NIFTY 50 return over 5, 20 or 60 sessions. Research setups only; no assumed fill.</p>
    <div className="notice" role="status">{error||(!data?"Loading scanner…":`Market date: ${data.marketDate??"unavailable"} · ${rows.filter(r=>r.status==="SETUP").length} setups · ${rows.filter(r=>r.status==="BLOCKED").length} blocked · generated ${data.generatedAt}`)}</div>
    {data?.warnings.map(w=><p key={w}>{w}</p>)}
    <label>Filter<select value={filter} onChange={e=>setFilter(e.target.value)}><option value="ALL">All constituents</option><option value="SETUP">Setups</option><option value="WATCH">Watch</option><option value="BLOCKED">Blocked</option><option value="PARTIAL">Partial data</option></select></label>
    <div className="table-wrap"><table><thead><tr><th>Stock</th><th>Sector index</th><th>Week ended</th><th>Previous RSI</th><th>RSI</th><th>RS5 pp</th><th>RS20 pp</th><th>RS60 pp</th><th>EOD close</th><th>Matched engines / signal</th><th>Data status</th></tr></thead>
    <tbody>{rows.filter(r=>filter==="ALL"||r.status===filter).map(r=><tr key={r.symbol}><td>{r.symbol}</td><td>{r.sectorIndex??r.sector??"—"}</td><td>{r.weeklyDate??"—"}</td><td>{fmt(r.previousRsi)}</td><td>{fmt(r.rsi)}</td><td>{fmt(r.rs?.["5"])}</td><td>{fmt(r.rs?.["20"])}</td><td>{fmt(r.rs?.["60"])}</td><td>{fmt(r.referenceClose)}</td><td>{r.matches?.map(m=><div key={m.signalId}>{names[m.strategy]??m.strategy} · RSI {m.rsiLevel} · {m.signalDate} · next open unfilled</div>)??"—"}</td><td>{r.status} {r.reasons.join("; ")}</td></tr>)}</tbody></table></div>
    <p className="muted">No auto orders, broker integration or Telegram delivery. Target tracking requires actual next-session opening prices and a durable trade ledger; not yet enabled.</p>
  </section>;
}
