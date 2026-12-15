#!/usr/bin/env python3
"""Resumable OHLC sidecars; never overwrite or guess original cash observations."""
import argparse
import datetime as dt
import json
import math
import time
from pathlib import Path
from fetch_cash_delivery import fetch_for_date, nse_opener
from fetch_positional_indices import atomic

CASH=Path("public/data/nse-cash-delivery")
ROOT=Path("public/data/nse-positional-ohlc")
FIELDS=("openPrice","highPrice","lowPrice")

def read(p):
    return json.loads(p.read_text(encoding="utf-8"))

def price(v):
    if isinstance(v,bool):
        raise ValueError("invalid boolean price")
    v=float(v)
    if not math.isfinite(v) or v<=0:
        raise ValueError("invalid OHLC price")
    return v

def unique(rows,date):
    result={}
    for r in rows:
        if r.get("series")!="EQ" or r.get("tradeDate")!=date:
            continue
        symbol=r["symbol"]
        if symbol in result:
            raise ValueError("duplicate EQ row "+symbol)
        result[symbol]=r
    return result

def bar(row):
    o,h,l,c=(price(row[k]) for k in (*FIELDS,"closePrice"))
    if not l<=min(o,c)<=max(o,c)<=h:
        raise ValueError("OHLC outside reported range")
    return {"openPrice":o,"highPrice":h,"lowPrice":l,"closePrice":c}

def reconcile(original, fetched, date):
    a=unique(original,date)
    b=unique(fetched,date)
    if not a:
        raise ValueError("empty cash session")
    out={}
    for sym,row in a.items():
        if sym not in b:
            continue
        try:
            x=bar(b[sym])
            if not math.isclose(x["closePrice"],price(row["closePrice"]),rel_tol=0,abs_tol=1e-6):
                continue
            out[sym]=x
        except (ValueError,TypeError,KeyError):
            continue
    return out

def overlay(payload,sidecar,date):
    if payload.get("marketDate")!=date or sidecar.get("marketDate")!=date:
        raise ValueError("OHLC date mismatch")
    data=sidecar.get("rows",{})
    source=sidecar.get("sourceUrl","")
    expected="https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_"+dt.date.fromisoformat(date).strftime("%d%m%Y")+".csv"
    if source!=expected:
        raise ValueError("OHLC provenance mismatch")
    out=[]
    for row in payload["rows"]:
        x=data.get(row.get("symbol")) if row.get("series")=="EQ" and row.get("tradeDate")==date else None
        if x:
            x=bar(x)
            if not math.isclose(x["closePrice"],price(row["closePrice"]),rel_tol=0,abs_tol=1e-6):
                raise ValueError("OHLC close reconciliation failed")
            for key in FIELDS:
                if row.get(key) is not None and not math.isclose(price(row[key]),x[key],rel_tol=0,abs_tol=1e-6):
                    raise ValueError("OHLC existing value conflict")
            row={**row,**{key:x[key] for key in FIELDS}}
        out.append(row)
    return out

def missing_for(payload,symbols):
    date=payload["marketDate"]
    rows=unique(payload["rows"],date)
    missing=[]
    for sym in sorted(symbols & rows.keys()):
        try:
            bar(rows[sym])
        except (ValueError,TypeError,KeyError):
            missing.append(sym)
    return missing

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--limit",type=int,choices=range(1,21),default=4)
    p.add_argument("--window",type=int,choices=range(65,1001),default=650)
    args=p.parse_args()
    symbols={s["symbol"] for s in read(Path("public/data/nifty50-constituents.json"))["stocks"]}
    paths=sorted(CASH.glob("????-??-??.json"),reverse=True)[:args.window]
    errors={}; missing={}; ready=0; attempts=0
    opener=None
    for path in paths:
        date=path.stem
        try:
            payload=read(path)
            if payload.get("marketDate")!=date:
                raise ValueError("cash date mismatch")
            side=ROOT/(date+".json")
            if side.exists():
                payload={**payload,"rows":overlay(payload,read(side),date)}
            needed=missing_for(payload,symbols)
            if needed and attempts<args.limit:
                attempts+=1
                if opener is None:
                    opener=nse_opener()
                try:
                    _,url,rows=fetch_for_date(dt.date.fromisoformat(date),opener=opener)
                    matched=reconcile(payload["rows"],rows,date)
                    if not matched:
                        raise ValueError("no matching OHLC rows")
                    candidate={"marketDate":date,"sourceUrl":url,"retrievedAt":dt.datetime.now(dt.timezone.utc).isoformat(),"rows":matched}
                    enriched=overlay(payload,candidate,date)
                    remaining=missing_for({**payload,"rows":enriched},symbols)
                    if len(remaining)<len(needed):
                        # Preserve previously reconciled bars if a report is partial.
                        old=read(side)["rows"] if side.exists() else {}
                        candidate["rows"]={**old,**matched}
                        atomic(side,candidate)
                        needed=remaining
                except (OSError,ValueError,KeyError,TypeError) as exc:
                    errors[date]=str(exc)[:300]
                time.sleep(.5)
            if needed:
                missing[date]=needed
            else:
                ready+=1
        except (OSError,ValueError,KeyError,TypeError) as exc:
            missing[date]=["ARCHIVE_INVALID"]
            errors[date]=str(exc)[:300]
    atomic(ROOT/"coverage.json",{"marketDate":paths[0].stem if paths else None,"scope":"current constituent rows present in cash archive",
            "expectedSessions":len(paths),"completeSessions":ready,"missing":missing,"errors":errors,"attempts":attempts,
            "status":"COMPLETE" if paths and not missing else "PARTIAL"})
    print("OHLC coverage",ready,"/",len(paths),"requests",attempts)

if __name__=="__main__":
    main()
