#!/usr/bin/env python3
"""Build a local fixed-universe research bundle from dated archives.

Explicit inputs, no automatic certification and no invented missing rows.
The output must stay outside the website's public data directory.
"""
import argparse
import hashlib
import json
from pathlib import Path
from positional_review import validate_calendar,validate_stock,iso,official
from positional_rsi import positive
from fetch_positional_indices import read_archive,atomic
from backfill_positional_ohlc import overlay,bar,unique

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def dated(root,asof):
    return {iso(p.stem):p for p in sorted(root.glob("????-??-??.json")) if p.stem<=asof}

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def assemble(universe,manifest,cash_root,index_root,fo_root,ohlc_root,start,asof):
    if not universe or len({s["symbol"] for s in universe})!=len(universe):
        raise ValueError("explicit nonempty fixed research universe required")
    symbols={s["symbol"] for s in universe}
    cash=dated(cash_root,asof)
    sessions=validate_calendar(manifest,list(cash),asof)
    if start not in sessions or start>asof:
        raise ValueError("start must be a trading session within scope")
    if min(cash)>start:
        raise ValueError("cash history starts after requested replay start")
    prior_weeks={tuple(__import__("datetime").date.fromisoformat(d).isocalendar()[:2])
                 for d in cash if d<start}
    warnings=[]
    if len(prior_weeks)<52:
        warnings.append("INSUFFICIENT_PRE_START_WARMUP")
    history={sym:[] for sym in symbols}
    indices={}; futures={}; sources={}; index_missing=[]; futures_missing=[]
    for date,path in cash.items():
        p=read(path)
        if p.get("marketDate")!=date or not official(p.get("sourceUrl")):
            raise ValueError("cash archive provenance mismatch "+date)
        sources["cash:"+date]=digest(path)
        side=ohlc_root/(date+".json")
        if side.exists():
            p={**p,"rows":overlay(p,read(side),date)}
            sources["ohlc:"+date]=digest(side)
        for sym,r in unique(p["rows"],date).items():
            if sym not in symbols:
                continue
            positive(r["closePrice"])
            # Partial OHLC remains explicit. Invalid complete bars never enter replay.
            if all(r.get(k) is not None for k in ("openPrice","highPrice","lowPrice")):
                bar(r)
            history[sym].append({k:r.get(k) for k in ("symbol","series","tradeDate","openPrice","highPrice","lowPrice","closePrice")})
        try:
            values=read_archive(date,index_root)
            sources["index:"+date]=digest(index_root/(date+".json"))
            for name,v in values.items():
                indices.setdefault(name,{})[date]=v
        except (OSError,ValueError,TypeError,KeyError):
            index_missing.append(date)
        fp=fo_root/(date+".json")
        try:
            f=read(fp)
            if f.get("marketDate")!=date or not official(f.get("sourceUrl")):
                raise ValueError("futures provenance mismatch")
            rows=f["rows"]
            if not isinstance(rows,list):
                raise ValueError("invalid futures rows")
            futures[date]=[r for r in rows if r.get("tradeDate")==date and r.get("symbol") in symbols]
            sources["futures:"+date]=digest(fp)
        except (OSError,ValueError,TypeError,KeyError):
            futures_missing.append(date)
    review={s:manifest["stocks"].get(s) for s in sorted(symbols)}
    if index_missing:
        warnings.append("INDEX_SESSIONS_MISSING")
    if futures_missing:
        warnings.append("FUTURES_SESSIONS_MISSING")
    if any(not validate_stock(r,asof) for r in review.values()):
        warnings.append("STOCK_REVIEW_INCOMPLETE")
    coverage={}
    for sym,rows in sorted(history.items()):
        dates={r["tradeDate"] for r in rows}
        coverage[sym]={"cashRows":len(rows),"firstCashDate":min(dates,default=None),
                       "lastCashDate":max(dates,default=None),
                       "missingSessionsFromFirstObservation":[d for d in sessions if dates and min(dates)<=d<=asof and d not in dates],
                       "missingOhlc":sum(any(r.get(k) is None for k in ("openPrice","highPrice","lowPrice")) for r in rows),
                       "reviewPresent":bool(validate_stock(review[sym],asof))}
    return {"universeMode":"FIXED_RESEARCH_UNIVERSE","stocks":universe,"sessions":sessions,
            "calendarVerifiedThrough":manifest["calendarVerifiedThrough"],"history":history,"indices":indices,
            "review":review,"futures":futures,"requestedFrom":start,"asof":asof,
            "sourceHashes":sources,"coverage":{"warnings":warnings,"cashSessions":len(cash),
            "firstCashDate":min(cash),"lastCashDate":max(cash),"indexMissing":index_missing,
            "futuresMissing":futures_missing,"stocks":coverage},"activationAuthorized":False}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--universe",required=True,type=Path,help="Explicit JSON array of symbols/sector records; not assumed historical membership")
    p.add_argument("--review",required=True,type=Path)
    p.add_argument("--cash-root",required=True,type=Path)
    p.add_argument("--index-root",required=True,type=Path)
    p.add_argument("--fo-root",required=True,type=Path)
    p.add_argument("--ohlc-root",required=True,type=Path)
    p.add_argument("--from",dest="start",required=True,type=iso)
    p.add_argument("--asof",required=True,type=iso)
    p.add_argument("--output",required=True,type=Path)
    a=p.parse_args()
    if "public" in a.output.resolve().parts:
        raise SystemExit("Research bundle must not be published under public/")
    result=assemble(read(a.universe),read(a.review),a.cash_root,a.index_root,a.fo_root,a.ohlc_root,a.start,a.asof)
    result["sourceHashes"].update({"universe":digest(a.universe),"review":digest(a.review)})
    atomic(a.output,result)
    print(json.dumps({k:v for k,v in result["coverage"].items() if k!="stocks"},indent=2))

if __name__=="__main__":
    main()
