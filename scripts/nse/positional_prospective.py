"""Prospective first-observation EOD candidate ledger and matured outcomes.
No retroactive candidate creation; no future prices in capture. No raw data
publication by default. Outcomes are revisable diagnostics, not actual fills.
"""
import argparse,hashlib,json,os,tempfile
from collections import Counter,defaultdict
from datetime import datetime,time as clock,timezone
from pathlib import Path
from math import isfinite
from statistics import mean
try:
    from .positional_intelligence_archive import timestamp,IST,persist,REQUIRED,digest
    from .positional_backtest import load
    from .positional_corporate_actions import load_actions,reconcile,adjusted_path
    from .positional_data_audit import audit
    from .positional_calendar_integrity import compare as calendar_compare
except ImportError:
    from positional_intelligence_archive import timestamp,IST,persist,REQUIRED,digest
    from positional_backtest import load
    from positional_corporate_actions import load_actions,reconcile,adjusted_path
    from positional_data_audit import audit
    from positional_calendar_integrity import compare as calendar_compare
HORIZONS=(1,3,5,10,15)
def positive(v):return isinstance(v,(int,float)) and not isinstance(v,bool) and isfinite(v) and v>0

def build(sector,catalysts,manifest,now):
    t=timestamp(now);local=t.astimezone(IST);day=local.date().isoformat()
    key=sector.get("membership_key");master=catalysts.get("master_selection",{})
    if local.time()<clock(15,30):return None,"BEFORE_MARKET_CLOSE"
    if sector.get("market_date")!=day or manifest.get("market_date")!=day or manifest.get("status") not in ("RESEARCH_READY","DEGRADED_RESEARCH"):
        return None,"UNMATCHED_READINESS"
    if not digest(key) or master.get("market_date")!=day or master.get("membership_key")!=key:
        return None,"UNMATCHED_MASTER"
    if master.get("status")!="RESEARCH_ONLY" or master.get("production_certified") is not False:
        return None,"MASTER_EVIDENCE_UNCONFIRMED"
    try:observed=timestamp(master["asof"]);ready=timestamp(manifest["observed_at"])
    except (ValueError,TypeError,KeyError,AttributeError):return None,"MISSING_OBSERVATION"
    if not datetime.combine(local.date(),clock(15,30),IST)<=observed<=ready<=t:return None,"OBSERVATION_ORDER_MISMATCH"
    hashes=manifest.get("hashes",{})
    required=(*REQUIRED,"nse-cash-delivery/"+day+".json")
    if not all(digest(hashes.get(p)) for p in required):return None,"MISSING_HASHES"
    members={};duplicates=set()
    for name,group in sector.get("sectors",{}).items():
        for s in group.get("symbols",[]):
            if s in members:duplicates.add(s)
            members[s]=name
    candidates={};counts=Counter()
    for name,rows in master.get("sectors",{}).items():
        rank={}
        for r in sector.get("stock_ranking",{}).get(name,[]):
            s=r["symbol"]
            if s in rank:duplicates.add(s)
            rank[s]=r
        for r in rows:
            s=r["symbol"];status=r.get("status","MISSING")
            counts[status]+=1
            if status!="MASTER_RESEARCH_WATCH":continue
            if s in candidates or s in duplicates or members.get(s)!=name:return None,"AMBIGUOUS_CANDIDATE"
            g=rank.get(s,{}).get("geometry") or {}
            if rank.get(s,{}).get("status")!="RESEARCH_ELIGIBLE" or g.get("source")!="OHLC_PIVOTS" or not all(positive(g.get(k)) for k in ("reference","invalidation","resistance","max_entry")):
                return None,"INVALID_CANDIDATE_GEOMETRY"
            if not g["invalidation"]<g["reference"]<g["resistance"] or g["max_entry"]<g["reference"]:
                return None,"INVALID_CANDIDATE_GEOMETRY"
            candidates[s]=dict(sector=name,reference=g["reference"],invalidation=g["invalidation"],
                resistance=g["resistance"],max_entry=g["max_entry"],status=status,
                ownership_status=r.get("ownership_status","MISSING"),breakout_quality_status=r.get("breakout_quality_status","MISSING"))
    return dict(schema_version=1,market_date=day,observed_at=now,master_asof=master["asof"],
        membership_key=key,source_bundle_sha256={p:hashes[p] for p in required},
        counts=dict(counts),candidates=candidates,production_certified=False,
        limitations="First observation preserved even when no candidate. Research shortlist only; no reconstructed historical signals."),"READY"

def capture(root,folder,now,authorized=False,public_authorized=False):
    if not authorized:return dict(status="DISABLED_STORAGE_AUTHORIZATION_REQUIRED")
    if "public" in folder.resolve().parts and not public_authorized:raise ValueError("Public redistribution authorization required")
    manifest=json.loads((root/"sector-eod-readiness.json").read_text())
    day=manifest.get("market_date")
    if not day:return dict(status="UNMATCHED_READINESS")
    if timestamp(now).astimezone(IST).date().isoformat()!=day:return dict(status="UNMATCHED_READINESS")
    data={}
    for p in (*REQUIRED,"nse-cash-delivery/"+day+".json"):
        raw=(root/p).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=manifest.get("hashes",{}).get(p):return dict(status="MANIFEST_HASH_MISMATCH",file=p)
        data[p]=json.loads(raw)
    record,status=build(data[REQUIRED[0]],data[REQUIRED[2]],manifest,now)
    if record is None:return dict(status=status)
    return dict(status=persist(folder,record),market_date=day,candidate_count=len(record["candidates"]))

def evaluate(records,days,cash,actions,events,cutoff,cost=.3):
    if len(days)!=len(cash) or days!=sorted(set(days)):raise ValueError("Invalid archive alignment")
    if not isinstance(cost,(float,int)) or isinstance(cost,bool) or not isfinite(cost) or not 0<=cost<100:raise ValueError("Invalid cost")
    t=timestamp(cutoff);last=t.astimezone(IST)
    allowed=last.date().isoformat()
    # A same-date EOD bar is not known before the close.
    eligible=[i for i,d in enumerate(days) if d<allowed or d==allowed and last.time()>=clock(15,30)]
    loc={days[i]:i for i in eligible};end=len(eligible)
    bad={(e["symbol"],e["date"]) for e in events}-set(actions)
    results=[];seen=set();captured=0
    for record in sorted(records,key=lambda r:r["market_date"]):
        day=record["market_date"];observed=timestamp(record["observed_at"]).astimezone(IST)
        if observed>t:continue
        if record.get("schema_version")!=1 or observed.date().isoformat()!=day or observed.time()<clock(15,30) or day in seen:
            raise ValueError("Invalid or duplicate prospective observation")
        seen.add(day);captured+=1
        for symbol,g in sorted(record["candidates"].items()):
            if day not in loc:
                results.append(dict(symbol=symbol,signal_date=day,status="SIGNAL_DATE_NOT_IN_ARCHIVE",horizons={}))
                continue
            i=loc[day];entry=i+1
            out=dict(symbol=symbol,signal_date=day,sector=g["sector"],horizons={})
            if entry>=end:
                out["status"]="PENDING_ENTRY";results.append(out);continue
            out["entry_date"]=days[entry]
            if (symbol,days[entry]) in bad or (symbol,days[entry]) in actions:
                out["status"]="ENTRY_ACTION_BOUNDARY";results.append(out);continue
            price=cash[entry].get(symbol,{}).get("close")
            if not positive(price):
                out["status"]="MISSING_ENTRY";results.append(out);continue
            out["status"]="ENTRY_PROXY_OBSERVED"
            out["entry_geometry"]="INVALIDATED" if price<=g["invalidation"] else "CHASE" if price>g["max_entry"] else "WITHIN_FROZEN_RANGE"
            for h in HORIZONS:
                if entry+h>=end:
                    out["horizons"][str(h)]=dict(status="PENDING");continue
                pathdays=days[entry:entry+h+1];prices=[x.get(symbol,{}).get("close") for x in cash[entry:entry+h+1]]
                if any(not positive(v) for v in prices):
                    out["horizons"][str(h)]=dict(status="MISSING_PATH");continue
                normalized,_=adjusted_path(symbol,pathdays,prices,actions)
                if normalized is None or any((symbol,d) in bad for d in pathdays) or any(abs(b/a-1)>=.25 for a,b in zip(normalized,normalized[1:])):
                    out["horizons"][str(h)]=dict(status="UNRESOLVED_ACTION_OR_JUMP");continue
                r=[100*(v/normalized[0]-1) for v in normalized[1:]]
                good=next((j for j,v in enumerate(r,1) if v>=2),None)
                adverse=next((j for j,v in enumerate(r,1) if v<=-2),None)
                out["horizons"][str(h)]=dict(status="MATURED",net_pct=r[-1]-cost,
                    mae_pct=min(0,*r),mfe_pct=max(0,*r),favorable_first=good is not None and (adverse is None or good<adverse),
                    invalidation_breached=any(v<=g["invalidation"] for v in normalized[1:]))
            results.append(out)
    summaries={}
    for h in HORIZONS:
        states=Counter();values=[]
        for row in results:
            x=row["horizons"].get(str(h),{"status":row["status"]})
            states[x["status"]]+=1
            if x["status"]=="MATURED":values.append(x)
        summaries[str(h)]=dict(counts=dict(states),mean_net_pct=mean(v["net_pct"] for v in values) if values else None,
            positive_pct=100*mean(v["net_pct"]>0 for v in values) if values else None,
            mean_mae_pct=mean(v["mae_pct"] for v in values) if values else None,
            invalidation_breach_pct=100*mean(v["invalidation_breached"] for v in values) if values else None)
    return dict(status="PROSPECTIVE_RESEARCH_ONLY",captured_sessions=captured,candidates=len(results),
        asof=cutoff,horizons=summaries,observations=results,production_certified=False,
        limitations="Next archived session close proxy, then 1/3/5/10/15 archived sessions. Calendar completeness not independently verified. Entry geometry is diagnostic; no selective exclusion of poor outcomes. Partial corporate actions, no actual fills. Overlapping observations are dependent.")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path("public/data"));p.add_argument("--archive",type=Path,required=True)
    p.add_argument("--authorize-storage",action="store_true");p.add_argument("--authorize-public-redistribution",action="store_true")
    p.add_argument("--evaluate",action="store_true");p.add_argument("--output",type=Path)
    p.add_argument("--calendar",type=Path,help="Require exact continuity against reviewed session dates before evaluating")
    a=p.parse_args();now=datetime.now(timezone.utc).isoformat()
    if not a.evaluate:
        print(json.dumps(capture(a.root,a.archive,now,a.authorize_storage,a.authorize_public_redistribution)));return
    if not a.output:p.error("Evaluation requires output")
    if not a.authorize_storage:p.error("Storage authorization required")
    if "public" in a.output.resolve().parts and not a.authorize_public_redistribution:p.error("Public redistribution authorization required")
    days,futures,cash,_=load(a.root)
    events=audit(days,cash,futures,[None]*len(days))["events"]
    _,accepted=reconcile(events,load_actions())
    records=[json.loads(x.read_text()) for x in sorted(a.archive.glob("*.json"))]
    continuity=None
    if a.calendar:
        continuity=calendar_compare(json.loads(a.calendar.read_text()),days)
        observed_dates=[r["market_date"] for r in records]
        if (continuity["status"]!="CONTINUITY_MATCHED" or
            any(d<continuity["from_date"] or d>continuity["to_date"] for d in observed_dates) or
            days and days[-1]>continuity["to_date"]):
            raise ValueError("Reviewed calendar gaps or insufficient range; outcomes not overwritten")
    report=evaluate(records,days,cash,accepted,events,now)
    report["calendar_continuity"]=continuity or {"status":"NOT_INDEPENDENTLY_REVIEWED"}
    if a.authorize_public_redistribution and "public" in a.output.resolve().parts:report.pop("observations")
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=a.output.parent,mode="w",encoding="utf-8",delete=False) as f:
        tmp=Path(f.name);json.dump(report,f,allow_nan=False);f.flush();os.fsync(f.fileno())
    try:os.replace(tmp,a.output)
    finally:tmp.unlink(missing_ok=True)
    print(json.dumps({k:v for k,v in report.items() if k!="observations"}))
if __name__=="__main__":main()
