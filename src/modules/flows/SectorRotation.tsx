import { useEffect, useState } from "react";

type Sector = {
  phase: string; confirmation: string; rotation_watch?: string; covered: number; members: number; symbols: string[];
  relative: Record<string, number>; returns: Record<string, number>; acceleration: number;
  relative5_rank: number; rank_improvement: number; acceleration_rank: number;
  breadth5: number; outperform_breadth5: number; above20: number; dispersion5: number;
  delivery_participation: number | null; oi_participation: number | null;
  delivery_coverage: number; oi_coverage: number;
};
type RankedStock = {symbol:string;rank:number;status:string;reasons:string[];relative5_pp:number;return5_pct:number;return20_pct:number;oi5_pct:number|null;delivery_value_ratio:number|null;geometry:{source:string;reference:number;invalidation:number;max_entry:number;resistance:number|null;reward_risk:number|null;risk_pct:number}|null};
type Persistence = {state:string;relative_blocks_pp:number[];outperform_breadth_blocks:number[];positive_block_streak:number;acceleration_pp:number;breadth_change_pp:number;cohort_members:number;benchmark_members:number;positioning:string};
type SectorRollover = {status:string;members:number;covered:number;relative_rank?:number;relative_roll_percentile?:number;relative_cost_percentile?:number;acceleration_pp?:number;outperform_breadth?:number;migration_breadth?:number;net_expansion_breadth?:number;rotation_watch?:string};
type StockRollover = {symbol:string;base_rank:number;status:string;reasons:string[];roll_percentile:number|null;cost_percentile:number|null;roll_percentile_change:number|null;positioning_state:string|null;post_expiry:{status:string;transition_date?:string;observations?:number;retained_oi_change_pct?:number;minimum_retained_oi_change_pct?:number}};
type Snapshot = {stock_rollover?:{status:string;sectors:Record<string,StockRollover[]>};sector_rollover?:{status:string;market_covered:number;sectors:Record<string,SectorRollover>};rotation_persistence?:Record<string,Persistence>;stock_ranking?:Record<string,RankedStock[]>;ranking_status?:string;
  status: string; market_date?: string; membership_mode?: string;
  membership_timestamp?: string; membership_key?: string; mapped_fo_stocks?: number; universe_fo_stocks?:number; unmapped_fo_stocks?:string[]; eligible_market_stocks?: number;
  sectors: Record<string, Sector>; limitations?: string;
};
const signed = (x: number | null | undefined) => x == null || !Number.isFinite(x) ? "—" : (x > 0 ? "+" : "") + x.toFixed(2);
const percentage = (x: number | null | undefined) => x == null || !Number.isFinite(x) ? "—" : (x * 100).toFixed(0) + "%";
type CatalystEvent = {symbol:string;kind:string;source:string;source_url:string;published_at:string;metric:string;period:string;unit:string;old:number|string;new:number|string};
type CatalystSector = {status:string;covered_stocks:number;mapped_stocks:number;positive_stocks:number;negative_stocks:number;mixed_stocks:number;recent_events:CatalystEvent[]};
function catalystAlignment(phase:string,c?:CatalystSector) {
  if (!c) return "NO VERIFIED EVIDENCE";
  if (c.status==="MIXED") return "CONFLICTING REVISIONS";
  if (c.status==="NEGATIVE_REVISION_WATCH" && (phase==="LEADING"||phase==="EMERGING")) return "FUNDAMENTAL HEADWIND";
  if (c.status==="POSITIVE_REVISION_WATCH" && (phase==="LEADING"||phase==="EMERGING")) return "FUNDAMENTAL ALIGNMENT WATCH";
  if (c.status==="POSITIVE_REVISION_WATCH") return "EARLY CATALYST WATCH";
  return c.status.replace(/_/g," ");
}
type LeadingLayer = {covered_stocks?:number;positive_stocks?:number;negative_stocks?:number;mixed_stocks?:number;status?:string;median_5d_pct?:number;source_count?:number};
type RevisionMomentum = {recent_stocks:number;prior_stocks:number;recent_balance:number|null;prior_balance:number|null;acceleration:number|null};
type LeadingSector = {mapped_stocks:number;layers:Record<string,LeadingLayer>};
type PublicBrokerNews = {status:string;matched:number;attribution:string;attribution_url:string;records:{publisher:string;source_url:string;seen_at:string;brokers:string[];symbols:string[]}[]};
type SectorDerivatives = {status:string;members:number;pcr_covered:number;iv_covered:number;median_oi_pcr:number|null;median_pcr_change:number|null;median_volume_pcr:number|null;median_atm_iv_pct:number|null;median_skew_vol_points:number|null;median_term_slope_vol_points:number|null;call_wall_release_breadth:number|null};
type DerivativesSnapshot = {status:string;market_date:string;membership_mode?:string;membership_timestamp?:string;membership_key?:string;eligible_stock_options:number;sectors:Record<string,SectorDerivatives>};
type Confluence = {market_date:string;sectors:Record<string,{status:string;options:string;fundamental:string;revision_covered_stocks:number;cohort_members:number}>};
type EarningsActuals = {status:string;attempted:number;extracted:number;records:{symbol:string;source_url:string;published_at:string;period_start:string;period_end:string;basis:string;revenue_inr:number;profit_inr:number;eps_inr:number;status:string}[]};
type StockEvidence = {symbol:string;base_rank:number;status:string;options:string;iv_status:string;pcr_change:number|null;atm_iv_pct:number|null;fundamental:string};
type StockConfluence = {market_date:string;membership_key:string;options_matched:boolean;catalyst_same_session_date:boolean;sectors:Record<string,StockEvidence[]>};
type RolloverOptionsRow = {symbol:string;base_rank:number;status:string;reasons:string[];futures_expiry:string|null;options_expiry:string|null;options:string;iv_status:string;pcr_change:number|null;atm_iv_pct:number|null;wing_skew_vol_points:number|null;iv_term_slope_vol_points:number|null};
type FundamentalConfluenceRow = {symbol:string;base_rank:number;status:string;reasons:string[];technical_status:string;fundamental_layers:Record<string,string>;broker_eps_state:string;positive_eps_brokers:string[]};
type CatalystSnapshot = {fundamental_confluence?:{status:string;market_date:string;membership_key:string;fundamental_covered_stocks:number;sectors:Record<string,FundamentalConfluenceRow[]>};rollover_options_confluence?:{status:string;market_date:string;membership_key:string;options_matched:boolean;sectors:Record<string,RolloverOptionsRow[]>};stock_confluence?:StockConfluence;official_earnings_actuals?:EarningsActuals;membership_scope?:string;confluence?:Confluence;public_broker_news?:PublicBrokerNews;fundamental_leaders?:{sectors:Record<string,LeadingSector>;rejected:number;conflicting_disclosures:number};revision_momentum?:Record<string,RevisionMomentum>;asof:string;sectors:Record<string,CatalystSector>;sources:Record<string,{status:string;matched?:number;received?:number}>;discovery_count:number;discovery:{symbol:string;source:string;source_url:string;published_at:string}[]};
const phases = ["LEADING", "EMERGING", "WEAKENING", "LAGGING", "NEUTRAL"];
const colors: Record<string,string> = { LEADING: "#16a34a", EMERGING: "#0891b2", WEAKENING: "#d97706", LAGGING: "#dc2626", NEUTRAL: "#64748b" };

export default function SectorRotation() {
  const [data, setData] = useState<Snapshot | null>(null);
  const [status, setStatus] = useState("Loading sector research snapshot…");
  const [catalysts,setCatalysts] = useState<CatalystSnapshot|null>(null);
  const [catalystStatus,setCatalystStatus] = useState("Loading catalyst evidence…");
  const [derivatives,setDerivatives] = useState<DerivativesSnapshot|null>(null);
  const [derivativeStatus,setDerivativeStatus] = useState("Loading derivative evidence…");
  const [phase, setPhase] = useState("ALL");
  const [order, setOrder] = useState("acceleration");
  useEffect(() => {
    const controller = new AbortController();
    fetch("data/sector-rotation-latest.json", {signal: controller.signal, cache:"no-cache"})
      .then(r => { if (!r.ok) throw new Error("Snapshot unavailable"); return r.json(); })
      .then((v: Snapshot) => {
        if (!v || typeof v.sectors !== "object" || v.sectors === null) throw new Error("Invalid snapshot");
        setData(v); setStatus(v.status);
      }).catch(() => { if (!controller.signal.aborted) setStatus("Sector snapshot unavailable. No signal inferred."); });
    return () => controller.abort();
  }, []);
  useEffect(() => {
    const controller=new AbortController();
    fetch("data/sector-catalysts-latest.json",{signal:controller.signal,cache:"no-cache"})
      .then(r=>{if(!r.ok) throw new Error("Unavailable"); return r.json();})
      .then((v:CatalystSnapshot)=>{if(!v?.sectors||!v?.sources||!Array.isArray(v.discovery)) throw new Error("Invalid catalyst data");setCatalysts(v);setCatalystStatus("Latest collected snapshot");})
      .catch(()=>{if(!controller.signal.aborted)setCatalystStatus("Catalyst data unavailable; no directional inference.");});
    return ()=>controller.abort();
  },[]);
  useEffect(() => {
    const controller=new AbortController();
    fetch("data/sector-options-latest.json",{signal:controller.signal,cache:"no-cache"})
      .then(r=>{if(!r.ok) throw new Error("Unavailable");return r.json();})
      .then((v:DerivativesSnapshot)=>{if(!v?.sectors) throw new Error("Invalid derivative snapshot");setDerivatives(v);setDerivativeStatus(v.status);})
      .catch(()=>{if(!controller.signal.aborted)setDerivativeStatus("No sector options snapshot available");});
    return ()=>controller.abort();
  },[]);
  const derivativesMatched=!!data&&!!derivatives&&data.market_date===derivatives.market_date&&data.membership_mode===derivatives.membership_mode&&!!data.membership_key&&data.membership_key===derivatives.membership_key;
  const all = Object.entries(data?.sectors ?? {});
  const rows = all.filter(([,x]) => phase === "ALL" || x.phase === phase)
    .sort((a,b) => order === "strength" ? a[1].relative5_rank-b[1].relative5_rank :
      order === "rank" ? b[1].rank_improvement-a[1].rank_improvement : b[1].acceleration-a[1].acceleration);
  return <section className="panel">
    <p className="eyebrow">POSITIONAL STOCK RESEARCH · EOD</p>
    <h2>Sector Rotation Intelligence PRO</h2>
    <p className="muted">Current leadership, emerging sectors and fading momentum. Stocks only; 10–15 session research horizon.</p>
    <div className="notice" role="status">{status} · Market date: {data?.market_date ?? "—"}</div>
    {data && <p className="muted">{data.membership_mode === "CURRENT_NIFTY50_STOCK_SUBSET_PREVIEW" ?
      "PARTIAL PREVIEW: current NIFTY 50 stock membership only. Not the complete F&O sector universe or historical certification." :
      data.membership_mode==="CURRENT_FO_CLASSIFICATION_PREVIEW"?"Current F&O classification preview (not historical membership)":data.membership_mode ?? "Membership unavailable"} · Membership: {data.membership_timestamp ?? "—"} · Mapped stocks: {data.mapped_fo_stocks ?? "—"}/{data.universe_fo_stocks ?? "—"} · Broad benchmark: {data.eligible_market_stocks ?? "—"} stocks.</p>}
    <div style={{display:"grid",gridTemplateColumns:"repeat(auto-fit,minmax(125px,1fr))",gap:10,margin:"12px 0"}}>
      {phases.map(p => <button type="button" key={p} onClick={() => setPhase(phase===p?"ALL":p)} aria-pressed={phase===p} style={{padding:12,border:`1px solid ${colors[p]}`,borderRadius:8,background:"transparent",color:"inherit",textAlign:"left"}}>
        <span style={{color:colors[p],fontWeight:700}}>{p}</span><br/><strong style={{fontSize:24}}>{data ? all.filter(([,x])=>x.phase===p).length : "—"}</strong>
      </button>)}
    </div>
    <div style={{display:"flex",gap:12,flexWrap:"wrap",margin:"12px 0"}}>
      <label>Phase <select value={phase} onChange={e=>setPhase(e.target.value)}><option>ALL</option>{phases.map(p=><option key={p}>{p}</option>)}</select></label>
      <label>Sort <select value={order} onChange={e=>setOrder(e.target.value)}><option value="acceleration">Emerging momentum</option><option value="strength">Current leadership</option><option value="rank">Rank improvement</option></select></label>
    </div>
    <div style={{overflowX:"auto"}}><table><thead><tr><th>Sector</th><th>Phase / evidence</th><th>RS rank</th><th>Rank Δ</th><th>3D RS</th><th>5D RS</th><th>10D RS</th><th>20D RS</th><th>Acceleration</th><th>5D breadth</th><th>Above SMA20</th><th>Delivery / coverage</th><th>OI / coverage</th><th>Fundamental catalysts</th><th>Stocks</th></tr></thead>
      <tbody>{rows.map(([name,x])=><tr key={name}><td><strong>{name}</strong></td><td><strong style={{color:colors[x.phase]}}>{x.phase}</strong><br/><small>{x.rotation_watch?.replace(/_/g," ") ?? "—"}</small><br/><small>{x.confirmation}</small></td><td>{x.relative5_rank}</td><td>{signed(x.rank_improvement)}</td>{[3,5,10,20].map(h=><td key={h}>{signed(x.relative[String(h)])}</td>)}<td>{signed(x.acceleration)}</td><td>{percentage(x.breadth5)}</td><td>{percentage(x.above20)}</td><td>{percentage(x.delivery_participation)} / {percentage(x.delivery_coverage)}</td><td>{percentage(x.oi_participation)} / {percentage(x.oi_coverage)}</td><td>{catalysts?.sectors[name] ? <><strong>{catalystAlignment(x.phase,catalysts.sectors[name])}</strong><br/><small>+{catalysts.sectors[name].positive_stocks} / −{catalysts.sectors[name].negative_stocks} · {catalysts.sectors[name].covered_stocks}/{catalysts.sectors[name].mapped_stocks} mapped</small></> : "NO VERIFIED EVIDENCE"}</td><td><details><summary>{x.covered}/{x.members}</summary>{x.symbols.join(", ")}</details></td></tr>)}</tbody></table></div>
    <h3>Sector Rollover Rotation</h3>
    <p className="muted">Prior-only expiry-cycle percentiles, matched stock cohort over five sessions. Migration and net expansion are separate unsigned positioning observations, not buying or selling confirmation. {data?.sector_rollover?.status ?? "ROLLOVER DATA UNAVAILABLE"} · Matched market stocks: {data?.sector_rollover?.market_covered ?? "—"}.</p>
    <div style={{overflowX:"auto"}}><table><thead><tr><th>Sector</th><th>Rollover watch</th><th>Coverage</th><th>Rank</th><th>Relative rollover percentile</th><th>Acceleration (pp)</th><th>Relative cost percentile</th><th>Outperformance breadth</th><th>Migration breadth</th><th>Net expansion breadth</th></tr></thead>
    <tbody>{Object.entries(data?.sector_rollover?.sectors ?? {}).sort((a,b)=>(a[1].relative_rank ?? 999)-(b[1].relative_rank ?? 999)).map(([name,x])=><tr key={name}><td><strong>{name}</strong></td><td>{(x.rotation_watch ?? x.status).replace(/_/g," ")}</td><td>{x.covered}/{x.members}</td><td>{x.relative_rank ?? "—"}</td><td>{signed(x.relative_roll_percentile)}</td><td>{signed(x.acceleration_pp)}</td><td>{signed(x.relative_cost_percentile)}</td><td>{percentage(x.outperform_breadth)}</td><td>{percentage(x.migration_breadth)}</td><td>{percentage(x.net_expansion_breadth)}</td></tr>)}</tbody></table></div>
    <h3>Stock Rollover Confluence &amp; Post-expiry Persistence</h3>
    <p className="muted">Independent research overlay; existing eligibility is never overridden. Retained-contract OI is unsigned and does not prove institutional buying. {data?.stock_rollover?.status ?? "DATA UNAVAILABLE"}.</p>
    {Object.entries(data?.stock_rollover?.sectors ?? {}).map(([name,items])=><details key={name}><summary>{name} · {items.filter(x=>x.status==="ROLLOVER_CONFLUENCE_WATCH").length} confluence watches / {items.length} ranked stocks</summary><div style={{overflowX:"auto"}}><table><thead><tr><th>Stock</th><th>Base rank</th><th>Status / reasons</th><th>Rollover percentile</th><th>Cost percentile</th><th>Percentile Δ</th><th>Positioning</th><th>Post-expiry evidence</th></tr></thead><tbody>{items.map(x=><tr key={x.symbol}><td>{x.symbol}</td><td>{x.base_rank}</td><td>{x.status.replace(/_/g," ")}<br/><small>{x.reasons.join(" · ")}</small></td><td>{signed(x.roll_percentile)}</td><td>{signed(x.cost_percentile)}</td><td>{signed(x.roll_percentile_change)}</td><td>{x.positioning_state?.replace(/_/g," ") ?? "—"}</td><td>{x.post_expiry.status.replace(/_/g," ")}<br/><small>{x.post_expiry.transition_date ?? "—"} · {x.post_expiry.observations ?? "—"} obs. · OI Δ {signed(x.post_expiry.retained_oi_change_pct)}%</small></td></tr>)}</tbody></table></div></details>)}
    <h3>Rollover + PCR + IV Confluence</h3>
    <p className="muted">Same-stock, same-expiry EOD evidence. Unsigned PCR hypotheses and model IV context, not independent directional votes. {catalysts?.rollover_options_confluence?.market_date===data?.market_date && catalysts?.rollover_options_confluence?.membership_key===data?.membership_key && !!data?.membership_key ? catalysts?.rollover_options_confluence?.status : "MATCHED BUNDLE UNAVAILABLE"}.</p>
    {catalysts?.rollover_options_confluence?.market_date===data?.market_date && catalysts?.rollover_options_confluence?.membership_key===data?.membership_key && !!data?.membership_key && Object.entries(catalysts?.rollover_options_confluence?.sectors ?? {}).map(([name,items])=><details key={name}><summary>{name} · {items.filter(x=>x.status==="ROLLOVER_OPTIONS_RESEARCH_WATCH").length} confluence watches / {items.length} stocks</summary><div style={{overflowX:"auto"}}><table><thead><tr><th>Stock</th><th>Base rank</th><th>Research status</th><th>Futures / options expiry</th><th>PCR evidence</th><th>PCR Δ</th><th>ATM IV %</th><th>Skew (vol pts)</th><th>Term slope (vol pts)</th></tr></thead><tbody>{items.map(x=><tr key={x.symbol}><td>{x.symbol}</td><td>{x.base_rank}</td><td>{x.status.replace(/_/g," ")}<br/><small>{x.reasons.join(" · ")}</small></td><td>{x.futures_expiry ?? "—"} / {x.options_expiry ?? "—"}</td><td>{x.options.replace(/_/g," ")}</td><td>{signed(x.pcr_change)}</td><td>{signed(x.atm_iv_pct)}</td><td>{signed(x.wing_skew_vol_points)}</td><td>{signed(x.iv_term_slope_vol_points)}</td></tr>)}</tbody></table></div></details>)}
    <h3>Fundamental + Rollover Intelligence</h3>
    <p className="muted">Authorized normalized facts only. EPS, guidance, surprise and growth evidence are separate from target revisions, disclosed transactions and technical positioning. No headline is a confirmed revision. {catalysts?.fundamental_confluence?.market_date===data?.market_date && catalysts?.fundamental_confluence?.membership_key===data?.membership_key && !!data?.membership_key ? catalysts?.fundamental_confluence?.status + " · Fundamental coverage: " + catalysts?.fundamental_confluence?.fundamental_covered_stocks : "MATCHED BUNDLE UNAVAILABLE"}.</p>
    {catalysts?.fundamental_confluence?.market_date===data?.market_date && catalysts?.fundamental_confluence?.membership_key===data?.membership_key && !!data?.membership_key && Object.entries(catalysts?.fundamental_confluence?.sectors ?? {}).map(([name,items])=><details key={name}><summary>{name} · {items.filter(x=>x.status==="MULTI_LAYER_RESEARCH_WATCH").length} multi-layer watches / {items.length} stocks</summary><div style={{overflowX:"auto"}}><table><thead><tr><th>Stock</th><th>Base rank</th><th>Status / reasons</th><th>Rollover options evidence</th><th>Broker EPS</th><th>Fundamental layers</th></tr></thead><tbody>{items.map(x=><tr key={x.symbol}><td>{x.symbol}</td><td>{x.base_rank}</td><td>{x.status.replace(/_/g," ")}<br/><small>{x.reasons.join(" · ")}</small></td><td>{x.technical_status.replace(/_/g," ")}</td><td>{x.broker_eps_state}<br/><small>{x.positive_eps_brokers.join(", ")}</small></td><td>{Object.entries(x.fundamental_layers).map(([k,v])=><div key={k}>{k.replace(/_/g," ")}: {v}</div>)}{!Object.keys(x.fundamental_layers).length && "NO VERIFIED FACTS"}</td></tr>)}</tbody></table></div></details>)}
    <h3>Sector Leadership Persistence &amp; Exhaustion</h3>
    <p className="muted">Four non-overlapping five-session blocks, oldest to latest, using the signal-date stock cohort. This is a retrospective price diagnostic, not the recorded duration of past live phases or a forecast.</p>
    <div style={{overflowX:"auto"}}><table><thead><tr><th>Sector</th><th>Rotation state</th><th>5D block RS −3</th><th>−2</th><th>−1</th><th>Current</th><th>Positive block streak</th><th>Acceleration pp</th><th>Breadth change pp</th><th>Positioning</th></tr></thead><tbody>{rows.map(([name])=>{const p=data?.rotation_persistence?.[name];return <tr key={name}><td>{name}</td><td>{p?.state.replace(/_/g," ")??"INSUFFICIENT HISTORY"}</td>{[0,1,2,3].map(i=><td key={i}>{signed(p?.relative_blocks_pp[i])}<br/><small>{percentage(p?.outperform_breadth_blocks[i])} outperform</small></td>)}<td>{p?.positive_block_streak??"—"}</td><td>{signed(p?.acceleration_pp)}</td><td>{signed(p?.breadth_change_pp)}</td><td>{p?.positioning??"—"}</td></tr>;})}</tbody></table></div>
    <h3>Positional Stock Research Ranking</h3>
    <p className="muted">{data?.ranking_status??"Unavailable"} · 60-session structure, sector alignment, stock participation and anti-chase checks. Rank is an ordinal diagnostic, not a probability or trade recommendation.</p>
    {rows.map(([name])=>{const ranked=data?.stock_ranking?.[name]??[];return ranked.length>0?<details key={"ranking"+name}><summary>{name} · {ranked.filter(r=>r.status==="RESEARCH_ELIGIBLE").length} research eligible / {ranked.length}</summary><div style={{overflowX:"auto"}}><table><thead><tr><th>Rank / Stock</th><th>Status / reason</th><th>Peer RS 5D</th><th>20D return</th><th>OI 5D</th><th>Delivery ratio</th><th>Reference / max entry proxy</th><th>Invalidation / resistance proxy</th><th>Risk / reward-risk</th></tr></thead><tbody>{ranked.map(r=><tr key={r.symbol}><td>{r.rank} · {r.symbol}</td><td>{r.status.replace(/_/g," ")}<br/><small>{r.reasons.map(x=>x.replace(/_/g," ")).join("; ")}</small></td><td>{signed(r.relative5_pp)}</td><td>{signed(r.return20_pct)}</td><td>{signed(r.oi5_pct)}</td><td>{signed(r.delivery_value_ratio)}</td><td>{signed(r.geometry?.reference)} / {signed(r.geometry?.max_entry)}</td><td>{signed(r.geometry?.invalidation)} / {signed(r.geometry?.resistance)}</td><td>{signed(r.geometry?.risk_pct)}% / {signed(r.geometry?.reward_risk)}<br/><small>{r.geometry?.source??"—"}</small></td></tr>)}</tbody></table></div></details>:null;})}
    <h3>Combined Stock Evidence · Positional EOD</h3>
    <p className="muted">Research-only overlay. Base eligibility is mandatory. Missing options or verified revisions cannot create an aligned watch. IV is volatility context, not direction.</p>
    {data?.membership_key&&data.membership_key===catalysts?.stock_confluence?.membership_key&&data.market_date===catalysts?.stock_confluence?.market_date ? rows.map(([name])=>{const evidence=catalysts?.stock_confluence?.sectors[name]??[];return evidence.length?<details key={"evidence"+name}><summary>{name} · {evidence.filter(e=>e.status==="ALIGNED_RESEARCH_WATCH").length} aligned research watches</summary><div style={{overflowX:"auto"}}><table><thead><tr><th>Stock / base rank</th><th>Combined status</th><th>Options evidence</th><th>PCR Δ</th><th>ATM IV</th><th>Verified revisions</th></tr></thead><tbody>{evidence.map(e=><tr key={e.symbol}><td>{e.symbol} / {e.base_rank}</td><td>{e.status.replace(/_/g," ")}</td><td>{e.options.replace(/_/g," ")}</td><td>{signed(e.pcr_change)}</td><td>{signed(e.atm_iv_pct)} · {e.iv_status.replace(/_/g," ")}</td><td>{e.fundamental}</td></tr>)}</tbody></table></div></details>:null;}) : <p className="muted">Matched stock confluence snapshot unavailable.</p>}
    <h3>Multi-Layer Rotation Watch</h3>
    <p className="muted">Research only; no calibrated probability. Public news mentions never count as directional votes.</p>
    {data&&catalysts?.confluence?.market_date===data.market_date&&<div style={{overflowX:"auto"}}><table><thead><tr><th>Sector</th><th>Combined status</th><th>Option positioning</th><th>Verified revisions</th></tr></thead><tbody>{rows.map(([name])=>{const c=catalysts?.confluence?.sectors[name];return <tr key={name}><td>{name}</td><td>{c?.status.replace(/_/g," ")??"—"}</td><td>{c?.options.replace(/_/g," ")??"—"}</td><td>{c?c.fundamental.replace(/_/g," ")+" · "+c.revision_covered_stocks+"/"+c.cohort_members:"—"}</td></tr>;})}</tbody></table></div>}
    <h3>Stock Options · Sector PCR & IV</h3>
    <p className="muted">{derivativeStatus} · Market date: {derivatives?.market_date??"—"} · {derivativesMatched?"Matching sector cohort metadata":"No matching sector snapshot; values withheld."}</p>
    {derivativesMatched&&<div style={{overflowX:"auto"}}><table><thead><tr><th>Sector</th><th>PCR coverage</th><th>Median OI PCR</th><th>PCR Δ</th><th>Volume PCR</th><th>IV coverage</th><th>ATM IV</th><th>IV skew</th><th>IV term slope</th><th>Call-wall release breadth</th></tr></thead><tbody>
      {rows.map(([name])=>{const d=derivatives?.sectors[name];return <tr key={name}><td>{name}</td><td>{d?d.pcr_covered+"/"+d.members:"—"}</td><td>{signed(d?.median_oi_pcr)}</td><td>{signed(d?.median_pcr_change)}</td><td>{signed(d?.median_volume_pcr)}</td><td>{d?d.iv_covered+"/"+d.members:"—"}</td><td>{signed(d?.median_atm_iv_pct)}</td><td>{signed(d?.median_skew_vol_points)}</td><td>{signed(d?.median_term_slope_vol_points)}</td><td>{percentage(d?.call_wall_release_breadth)}</td></tr>;})}
    </tbody></table></div>}
    <p className="muted">Equal-stock median, unsigned PCR and model-estimated IV. No dealer-flow or direction inference.</p>
    <h3>Foreign Broker & Earnings Catalyst Watch</h3>
    <p className="muted">{catalystStatus} · Collected: {catalysts?.asof ?? "—"} · {catalysts?.membership_scope??"Membership unavailable"}. May contain disclosures after the EOD price snapshot; not included in historical rankings.</p>
    {catalysts && <><div style={{display:"flex",gap:12,flexWrap:"wrap"}}>{Object.entries(catalysts.sources).map(([k,v])=><span key={k}><strong>{k}</strong>: {v.status}{v.matched!==undefined ? " ("+v.matched+" matched)" : ""}</span>)}</div>
      {Object.entries(catalysts.sectors).map(([name,x])=><details key={name}><summary>{name}: {x.status.replace(/_/g," ")}</summary><div style={{overflowX:"auto"}}><table><thead><tr><th>Stock</th><th>Source / published</th><th>Metric / period</th><th>Previous → revised</th></tr></thead><tbody>{x.recent_events.map((e,i)=><tr key={i}><td>{e.symbol}</td><td><a href={e.source_url} target="_blank" rel="noreferrer">{e.source}</a><br/>{e.published_at}</td><td>{e.kind} · {e.metric} · {e.period}</td><td>{e.old} → {e.new} {e.unit}</td></tr>)}</tbody></table></div></details>)}
      <details><summary>Official filing discovery ({catalysts.discovery_count}) — not verified revisions</summary>{catalysts.discovery.map((e,i)=><p key={i}>{e.symbol} · {e.published_at} · <a href={e.source_url} target="_blank" rel="noreferrer">{e.source}</a></p>)}</details></>}
    <h3>Free Public Foreign Broker Coverage</h3>
    <p className="muted">News discovery, not verified research reports. GDELT seen time is not publication time. No directional vote is assigned.</p>
    {catalysts?.public_broker_news ? <><p>{catalysts.public_broker_news.status} · {catalysts.public_broker_news.matched} matching links · Data: <a href="https://www.gdeltproject.org/" target="_blank" rel="noreferrer">The GDELT Project</a></p>
      <div style={{overflowX:"auto"}}><table><thead><tr><th>Broker mentions</th><th>Matched stocks</th><th>Seen time</th><th>Original source</th></tr></thead><tbody>{catalysts.public_broker_news.records.map(r=><tr key={r.source_url}><td>{r.brokers.join(", ")}</td><td>{r.symbols.join(", ")||"Unmapped"}</td><td>{r.seen_at}</td><td><a href={r.source_url} target="_blank" rel="noreferrer">{r.publisher}</a></td></tr>)}</tbody></table></div></>:<p className="muted">Public broker discovery snapshot unavailable.</p>}
    <h3>Official Quarterly Earnings · Extracted Actuals</h3>
    <p className="muted">Free NSE filing extraction. Review required; not analyst estimates or management guidance. Standalone and consolidated data are kept separate.</p>
    {catalysts?.official_earnings_actuals ? <><p>{catalysts.official_earnings_actuals.status} · {catalysts.official_earnings_actuals.extracted}/{catalysts.official_earnings_actuals.attempted} filings extracted</p><div style={{overflowX:"auto"}}><table><thead><tr><th>Stock</th><th>Quarter / basis</th><th>Revenue ₹ crore</th><th>Profit ₹ crore</th><th>EPS ₹</th><th>Original filing</th></tr></thead><tbody>{catalysts.official_earnings_actuals.records.map(e=><tr key={e.source_url}><td>{e.symbol}</td><td>{e.period_start} — {e.period_end}<br/>{e.basis}</td><td>{signed(e.revenue_inr/1e7)}</td><td>{signed(e.profit_inr/1e7)}</td><td>{signed(e.eps_inr)}</td><td><a href={e.source_url} target="_blank" rel="noreferrer">NSE</a><br/>{e.published_at}</td></tr>)}</tbody></table></div></>:<p className="muted">Official earnings extraction snapshot unavailable.</p>}
    <h3>Fundamental Leading Indicators</h3>
    <p className="muted">30-day verified disclosures; revision acceleration compares recent 10 days with the preceding 20 days. Coverage is not a measure of total fund flows.</p>
    {catalysts && <div style={{overflowX:"auto"}}><table><thead><tr><th>Sector</th><th>Evidence layer</th><th>Covered stocks</th><th>Positive / negative / mixed</th><th>Context</th></tr></thead><tbody>
      {Object.entries(catalysts.fundamental_leaders?.sectors??{}).flatMap(([name,x])=>Object.entries(x.layers).map(([kind,l])=><tr key={name+kind}><td>{name}</td><td>{kind.replace(/_/g," ")}</td><td>{l.covered_stocks===undefined?"—":l.covered_stocks+"/"+x.mapped_stocks}</td><td>{l.positive_stocks===undefined?"—":l.positive_stocks+" / "+l.negative_stocks+" / "+l.mixed_stocks}</td><td>{l.median_5d_pct===undefined?l.status?.replace(/_/g," "):signed(l.median_5d_pct)+"% · "+l.source_count+" sources"}</td></tr>))}
      {Object.entries(catalysts.revision_momentum??{}).map(([name,x])=><tr key={name+"revision"}><td>{name}</td><td>EPS / Guidance Revision Momentum</td><td>{x.recent_stocks} recent / {x.prior_stocks} prior</td><td>—</td><td>{x.acceleration===null?"Insufficient history":signed(x.acceleration*100)+" pp balance change"}</td></tr>)}
    </tbody></table></div>}
    {(!catalysts || (!Object.keys(catalysts.fundamental_leaders?.sectors??{}).length&&!Object.keys(catalysts.revision_momentum??{}).length))&&<p className="muted">No verified leading-indicator facts available. Authorized feed may be unconfigured.</p>}
    <p className="muted">Missing broker access or missing facts are not a neutral or positive rating. Verified revisions are a separate evidence layer, not a calibrated forecast.</p>
    {rows.length===0 && <p className="muted">No sectors with adequate coverage for this view.</p>}
    <p className="muted">RS and acceleration are percentage-point differences versus the eligible stock universe. Rank change compares the current and prior five-session windows using the same cohort. {data?.limitations ?? ""} Neither a phase label nor a supported status is a validated prediction or trade recommendation.</p>
  </section>;
}
