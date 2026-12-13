"""Readiness gate for the scheduled stock-only EOD research publication.

Core dated data must agree. Optional missing sources are explicitly degraded,
not silently promoted to healthy or turned into signals. No network requests.
"""
import argparse
import hashlib
import json
from datetime import datetime,timezone,timedelta,date
from pathlib import Path

FILES={"futures":"nse-fo-latest.json","sector":"sector-rotation-latest.json",
       "options":"sector-options-latest.json","catalysts":"sector-catalysts-latest.json",
       "classification":"fo-sector-membership-latest.json"}
IST=timezone(timedelta(hours=5,minutes=30))

def read(root,path):
    raw=(root/path).read_bytes()
    obj=json.loads(raw)
    if not isinstance(obj,dict):raise ValueError('Expected JSON object')
    return obj,hashlib.sha256(raw).hexdigest()

def build(root,now):
    data={};hashes={};errors=[];warnings=[]
    for key,path in FILES.items():
        try:data[key],hashes[path]=read(root,path)
        except (OSError,ValueError,TypeError):
            errors.append("MISSING_OR_INVALID_"+key.upper())
    fo=data.get("futures",{});s=data.get("sector",{});o=data.get("options",{})
    c=data.get("catalysts",{});m=data.get("classification",{})
    day=fo.get("marketDate");symbols=set()
    try:
        date.fromisoformat(day)
        symbols={r["symbol"] for r in fo["rows"] if r.get("instrumentType") in ("STF","FUTSTK") and r.get("tradeDate")==day}
        if not symbols or any(r.get("tradeDate")!=day for r in fo["rows"]):
            errors.append("INVALID_FUTURES_DATE_OR_UNIVERSE")
    except (ValueError,TypeError,KeyError):errors.append("INVALID_FUTURES_DATE_OR_UNIVERSE")
    if day:
        try:
            cash,digest=read(root,"nse-cash-delivery/"+day+".json")
            hashes["nse-cash-delivery/"+day+".json"]=digest
            if cash.get("marketDate")!=day:errors.append("CASH_DATE_MISMATCH")
            covered={r["symbol"] for r in cash["rows"] if r.get("tradeDate")==day and r.get("series")=="EQ"}
            if not symbols or len(covered&symbols)/len(symbols)<.9:errors.append("INSUFFICIENT_MATCHED_CASH")
        except (OSError,ValueError,TypeError,KeyError):errors.append("MISSING_MATCHED_CASH")
    if s.get("market_date")!=day or not s.get("membership_key") or not s.get("sectors"):
        errors.append("INVALID_SECTOR_SNAPSHOT")
    if o.get("market_date")!=day or o.get("membership_key")!=s.get("membership_key"):
        errors.append("OPTIONS_COHORT_MISMATCH")
    if c.get("stock_confluence",{}).get("market_date")!=day or c.get("stock_confluence",{}).get("membership_key")!=s.get("membership_key"):
        errors.append("CATALYST_COHORT_MISMATCH")
    if m.get("market_date")!=day:errors.append("CLASSIFICATION_DATE_MISMATCH")
    elif m.get("status")!="FETCHED" or m.get("mapped_count",0)<.9*len(symbols):warnings.append("LIMITED_CLASSIFICATION")
    if not o.get("stocks"):warnings.append("NO_USABLE_STOCK_OPTIONS")
    if c.get("sources",{}).get("FREE_PUBLIC_BROKER_NEWS",{}).get("status")!="FETCHED":warnings.append("FREE_BROKER_COVERAGE_LIMITED")
    if not c.get("official_earnings_actuals",{}).get("extracted"):warnings.append("NO_EXTRACTED_EARNINGS")
    if not c.get("sectors"):warnings.append("NO_VERIFIED_REVISION_EVIDENCE")
    t=datetime.fromisoformat(now.replace("Z","+00:00"))
    if t.tzinfo is None:raise ValueError("Timezone required")
    if day and day!=t.astimezone(IST).date().isoformat():warnings.append("MARKET_DATE_NOT_TODAY")
    return dict(status="BLOCKED" if errors else "DEGRADED_RESEARCH" if warnings else "RESEARCH_READY",
        market_date=day,observed_at=now,stock_universe=len(symbols),errors=errors,warnings=warnings,
        hashes=hashes,production_certified=False,
        limitations="Publication integrity only. Does not certify strategy returns or live data rights.")

def persist(root,result):
    path=root/"sector-eod-readiness.json"
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(result,allow_nan=False,separators=(",",":")),encoding="utf-8")
    tmp.replace(path)

def reuse_or_preview(root,now):
    """An ordinary code deployment never polls third-party catalyst feeds.
    Use only a persisted, hash-matched EOD manifest. If unavailable, publish
    local sector preview and omit incompatible optional snapshots from this build.
    """
    try:
        manifest,_=read(root,"sector-eod-readiness.json")
        fo,_=read(root,FILES["futures"])
        required=set(FILES.values())|{"nse-cash-delivery/"+fo["marketDate"]+".json"}
        hashes=manifest["hashes"]
        if (manifest.get("status") in ("DEGRADED_RESEARCH","RESEARCH_READY")
            and manifest.get("market_date")==fo["marketDate"] and required.issubset(hashes)
            and all(read(root,p)[1]==hashes[p] for p in required)):
            print("Reusing validated EOD snapshot:",manifest["market_date"])
            return manifest
    except (OSError,ValueError,KeyError,TypeError):pass
    try:
        from .build_positional_sector import build as local_sector
    except ImportError:
        from build_positional_sector import build as local_sector
    sector=local_sector(root)
    path=root/FILES["sector"]
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(sector,allow_nan=False,separators=(",",":")),encoding="utf-8")
    tmp.replace(path)
    for k in ("options","catalysts"):
        (root/FILES[k]).unlink(missing_ok=True)
    result=dict(status="LOCAL_PREVIEW_ONLY",market_date=sector.get("market_date"),
        observed_at=now,errors=[],warnings=["NO_VALIDATED_PERSISTED_EOD_BUNDLE"],
        production_certified=False,hashes={})
    persist(root,result)
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=Path("public/data"))
    p.add_argument("--reuse-or-preview",action="store_true")
    a=p.parse_args()
    now=datetime.now(timezone.utc).isoformat()
    if a.reuse_or_preview:
        print(json.dumps(reuse_or_preview(a.root,now),indent=2))
        raise SystemExit(0)
    result=build(a.root,now)
    persist(a.root,result)
    print(json.dumps(result,indent=2))
    if result["status"]=="BLOCKED":raise SystemExit(1)
