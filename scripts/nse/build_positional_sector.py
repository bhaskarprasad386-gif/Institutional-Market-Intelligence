"""Build compact latest sector diagnostic from locally available EOD archives.

No downloads. Current classification is a preview, never historical evidence.
"""
import argparse
import json
import hashlib
from pathlib import Path
try:
    from .positional_backtest import cash_snapshot, futures_snapshot
    from .positional_sector import snapshot
    from .positional_sector_rank import rank_stocks
    from .positional_sector_persistence import persistence
    from .positional_sector_rollover import profiles,aggregate as aggregate_rollover
    from .positional_data_audit import audit as archive_audit
    from .positional_rollover_confluence import overlay as rollover_overlay
    from .positional_eod_quality import build as eod_quality
except ImportError:
    from positional_backtest import cash_snapshot, futures_snapshot
    from positional_sector import snapshot
    from positional_sector_rank import rank_stocks
    from positional_sector_persistence import persistence
    from positional_sector_rollover import profiles,aggregate as aggregate_rollover
    from positional_data_audit import audit as archive_audit
    from positional_rollover_confluence import overlay as rollover_overlay
    from positional_eod_quality import build as eod_quality


def build(root):
    fo=root/"nse-fo-history"
    items=sorted(json.loads((fo/"index.json").read_text())["dates"],key=lambda x:x["marketDate"])[-258:]
    if len(items)<26:
        return dict(status="INSUFFICIENT_HISTORY",sectors={})
    days=[x["marketDate"] for x in items]
    if len(set(days))!=len(days):
        raise ValueError("Duplicate archive dates")
    day=days[-1]
    payload=json.loads((fo/items[-1]["path"]).read_text())
    symbols={r["symbol"] for r in payload["rows"] if r.get("instrumentType") in ("STF","FUTSTK")}
    cash=[]
    futures=[]
    for i,item in enumerate(items):
        d=item["marketDate"]
        path=root/"nse-cash-delivery"/(d+".json")
        if not path.exists():
            cash.append({})
        else:
            data=json.loads(path.read_text())
            if data["marketDate"]!=d:
                raise ValueError("Cash date mismatch")
            cash.append(cash_snapshot(data["rows"],d,symbols))
        data=json.loads((fo/item["path"]).read_text())
        if data["marketDate"]!=d:
            raise ValueError("FO date mismatch")
        futures.append(futures_snapshot(data["rows"],d,{s:x["close"] for s,x in cash[-1].items()}))
    source=root/"nse-sector-history"/(day+".json")
    if source.exists():
        p=json.loads(source.read_text())
        if p.get("marketDate")!=day or p.get("asOf")!=day or not isinstance(p.get("membership"),dict):
            raise ValueError("Invalid dated sector membership")
        membership=p["membership"]
        mode="DATED_MEMBERSHIP"
        stamp=day
        minimum=5
    else:
        expanded=root/"fo-sector-membership-latest.json"
        broad=json.loads(expanded.read_text()) if expanded.exists() else {}
        if broad.get("status")=="FETCHED" and broad.get("market_date")==day and broad.get("mapped_count",0)>=50:
            membership={x["symbol"]:x["sector"] for x in broad["stocks"]}
            mode="CURRENT_FO_CLASSIFICATION_PREVIEW"
            stamp=broad["observed_at"]
            minimum=5
        else:
            source=root/"nifty50-constituents.json"
            if not source.exists():
                return dict(status="MISSING_MEMBERSHIP",market_date=day,sectors={})
            p=json.loads(source.read_text())
            membership={x["symbol"]:x["sector"] for x in p.get("stocks",[]) if x.get("symbol") and x.get("sector")}
            mode="CURRENT_NIFTY50_STOCK_SUBSET_PREVIEW"
            stamp=p.get("updatedAt")
            minimum=3
    sectors,features=snapshot(membership,cash[-26:],futures[-6:],min_members=minimum)
    ranked=rank_stocks(sectors,features,cash[-61:])
    rotation_persistence=persistence(sectors,features,cash)
    events=archive_audit(days,cash,futures,[None]*len(days))["events"]
    rolls=profiles(days,futures,events,{day,days[-6],*days[-3:]})
    sector_rollover=aggregate_rollover(sectors,features,rolls.get(day,{}),rolls.get(days[-6],{}))
    stock_rollover=rollover_overlay(ranked,sector_rollover,rolls.get(day,{}),rolls.get(days[-6],{}),days,futures,events)
    quality=eod_quality(days,cash,futures,ranked,rolls,events)
    cohort_key=hashlib.sha256(json.dumps({k:x["symbols"] for k,x in sectors.items()},sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return dict(status="RESEARCH_ONLY" if sectors else "INSUFFICIENT_COVERAGE",
        membership_key=cohort_key,
        market_date=day,membership_mode=mode,membership_timestamp=stamp,
        mapped_fo_stocks=len(symbols&set(membership)),universe_fo_stocks=len(symbols),unmapped_fo_stocks=sorted(symbols-set(membership)),eligible_market_stocks=len(features),
        sectors=sectors,sector_rollover=sector_rollover,stock_rollover=stock_rollover,rotation_persistence=rotation_persistence,breakout_quality=quality,stock_ranking=ranked,ranking_status="RESEARCH_ONLY" if ranked else "INSUFFICIENT_HISTORY",limitations="Equal-stock median, not index performance. Current membership preview covers only a subset. OI and delivery are not verified fund flows. Phase labels are uncalibrated hypotheses.")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=Path("public/data"))
    p.add_argument("--output",type=Path,default=Path("public/data/sector-rotation-latest.json"))
    a=p.parse_args()
    data=build(a.root)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    tmp=a.output.with_suffix(".tmp")
    tmp.write_text(json.dumps(data,separators=(",",":"),allow_nan=False),encoding="utf-8")
    tmp.replace(a.output)
    print(json.dumps(data,indent=2,allow_nan=False))
