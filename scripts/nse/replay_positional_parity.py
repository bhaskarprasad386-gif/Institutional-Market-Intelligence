#!/usr/bin/env python3
"""Offline research replay and exact historical reference comparison.

Never writes production signals or certifies activation. Input is a normalized
research bundle, not an implicitly trusted production review manifest.
"""
import argparse
import csv
import datetime as dt
import hashlib
import json
import math
from collections import Counter
from pathlib import Path
from positional_rsi import evaluate, LEGACY_ENGINES, RESEARCH_ENGINES, RSI35_ENGINES, TRIPLE_RS_ENGINES
from positional_trade_ledger import track
from positional_benchmark import annotate_horizon
from positional_review import validate_stock
from fetch_positional_indices import atomic

ENGINES=LEGACY_ENGINES
TARGETS=("10","20","30")

def iso(x):
    if dt.date.fromisoformat(x).isoformat()!=x:
        raise ValueError("noncanonical date")
    return x

def flag(x):
    if str(x).strip().lower() in ("true","1"):
        return True
    if str(x).strip().lower() in ("false","0"):
        return False
    raise ValueError("invalid reference flag")

def finite(x):
    x=float(x)
    if not math.isfinite(x):
        raise ValueError("nonfinite value")
    return x

def key(engine,symbol,signal,confirmation,level):
    return (engine,symbol,iso(signal),iso(confirmation),int(level))

def reference(path):
    rows={}
    with path.open(newline="",encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            s=int(r["strategy_id"])
            engines=[]
            if s==2:
                engines=[ENGINES[0]]
                for engine,field in zip(ENGINES[1:4],("RS20_positive","RS5_and_RS20","RS20_and_RS60")):
                    if flag(r[field]):
                        engines.append(engine)
            elif s==1 and flag(r["RS20_positive"]):
                engines=[ENGINES[4]]
            if not engines:
                continue
            t=str(int(r["target_pct"]))
            if t not in TARGETS:
                raise ValueError("unknown target")
            for engine in engines:
                k=key(engine,r["symbol"],r["signal_date"],r["confirmation_date"],r["threshold"])
                v={"entryDate":iso(r["entry_date"]),"entryPrice":finite(r["entry_price"]),"rsi":finite(r["rsi"])}
                e=rows.setdefault(k,{**v,"targets":{}})
                if any(e[n]!=v[n] for n in v) or t in e["targets"]:
                    raise ValueError("duplicate or conflicting reference row: "+str(k))
                status=r["status"]
                if status not in ("WIN","FAILED","PENDING","REVIEW"):
                    raise ValueError("unknown reference status")
                date=r["target_date"].strip() or None
                if status=="WIN" and not date:
                    raise ValueError("missing target date")
                e["targets"][t]={"status":status,"date":iso(date) if date else None}
    if not rows or any(set(x["targets"])!=set(TARGETS) for x in rows.values()):
        raise ValueError("reference missing complete 10/20/30 target rows")
    return rows

def replay(bundle,start,end,asof,engines=ENGINES):
    if not engines or not set(engines)<=set(RESEARCH_ENGINES):
        raise ValueError("unknown replay engine scope")
    sessions=bundle["sessions"]
    if sessions!=sorted(set(sessions)) or not sessions:
        raise ValueError("invalid session order")
    for d in sessions:
        iso(d)
    if not start<=end<=asof or asof not in sessions:
        raise ValueError("invalid replay interval")
    week_end=(dt.date.fromisoformat(asof)+dt.timedelta(days=6-dt.date.fromisoformat(asof).weekday())).isoformat()
    if bundle.get("calendarVerifiedThrough","")<week_end:
        raise ValueError("calendar must include full final week")
    if bundle.get("universeMode")!="FIXED_RESEARCH_UNIVERSE":
        raise ValueError("explicit fixed research universe required; historical membership not inferred")
    stocks=bundle["stocks"]
    if not stocks or len({s["symbol"] for s in stocks})!=len(stocks):
        raise ValueError("empty or duplicate universe")
    observed={}; coverage={}; counts=Counter()
    # Slice price history at each observation, never include future closes.
    for stock in stocks:
        sym=stock["symbol"]
        history=bundle["history"].get(sym,[])
        dates=[r["tradeDate"] for r in history]
        if dates!=sorted(set(dates)):
            raise ValueError("duplicate/unordered history: "+sym)
        review=bundle["review"].get(sym)
        final_review=validate_stock(review,asof)
        cursor=0
        for i,d in enumerate(sessions):
            if d>end:
                break
            while cursor<len(history) and history[cursor]["tradeDate"]<=d:
                cursor+=1
            if d<start:
                continue
            # Only sessions with a next known entry inside the audit cutoff
            # belong to the historical trade comparison.
            if i+1>=len(sessions) or sessions[i+1]>asof:
                continue
            result=evaluate(stock,history[:cursor],sessions,bundle["indices"],validate_stock(review,d),d,bundle.get("futures",{}),include_rsi35=bool(set(engines)&(set(RSI35_ENGINES)|{TRIPLE_RS_ENGINES[1]})))
            status=result["status"]
            coverage[sym,d]={"status":status,"reasons":result.get("reasons",[])}
            counts[status]+=1
            if status=="BLOCKED":
                continue
            for m in result.get("matches",[]):
                if m["strategy"] not in engines:
                    continue
                k=key(m["strategy"],sym,m["signalDate"],m["confirmationDate"],m["rsiLevel"])
                if k in observed:
                    raise ValueError("duplicate replay key")
                # Tracking receives only the exact next scheduled open; target
                # observations are cut off at the requested historical asof.
                t=track({"symbol":sym,"confirmationDate":d},history,sessions,final_review,asof)
                horizons={h:annotate_horizon(t.get(h),t.get("entryDate"),bundle.get("benchmarkOpens",{}),bundle["indices"].get("NIFTY 50",{}),sessions) for h in ("sixMonths","oneYear")}
                observed[k]={"entryDate":t.get("entryDate"),"entryPrice":t.get("simulatedEntryPrice"),
                             "rsi":m["rsi"],"targets":t.get("oneYear",{}).get("targets",{}),
                             "trackingStatus":t["status"],"sixMonths":horizons["sixMonths"],"oneYear":horizons["oneYear"],"rs":m.get("rs",{})}
    return observed,coverage,dict(counts)

def compare(expected,observed,coverage,counts,rsi_tol=.01,price_tol=.01):
    reports=[]
    stats={e:Counter() for e in ENGINES}
    mapping={"HIT":"WIN","NOT_HIT":"FAILED","PENDING":"PENDING","CORPORATE_ACTION_REVIEW":"REVIEW"}
    for k in sorted(set(expected)|set(observed)):
        e=expected.get(k); a=observed.get(k); engine,sym,signal,conf,level=k
        info=coverage.get((sym,conf),{})
        errors=[]
        if e is None:
            state="EXTRA_SIGNAL"
        elif a is None:
            state="UNCOMPARABLE" if not info or info.get("status") in ("BLOCKED","PARTIAL") or info.get("reasons") else "MISSING_SIGNAL"
        else:
            if e["entryDate"]!=a["entryDate"]:
                errors.append("ENTRY_DATE")
            if a["entryPrice"] is None or abs(e["entryPrice"]-a["entryPrice"])>price_tol:
                errors.append("ENTRY_PRICE")
            if abs(e["rsi"]-a["rsi"])>rsi_tol:
                errors.append("RSI")
            for t in TARGETS:
                x=e["targets"][t]; y=a["targets"].get(t,{})
                if x["status"]!=mapping.get(y.get("status")):
                    errors.append("TARGET_"+t+"_STATUS")
                if x["status"]=="WIN" and x["date"]!=y.get("date"):
                    errors.append("TARGET_"+t+"_DATE")
            state="MISMATCH" if errors else "EXACT_MATCH"
        c=stats[engine]
        if e is not None:
            c["expected"]+=1
        if a is not None:
            c["observed"]+=1
        c[state]+=1
        reports.append({"strategy":engine,"symbol":sym,"signalDate":signal,"confirmationDate":conf,"rsiLevel":level,
                        "status":state,"differences":errors,"coverage":info,"expected":e,"observed":a})
    complete=bool(expected) and all(any(k[0]==e for k in expected) for e in ENGINES)
    exact=complete and all(r["status"]=="EXACT_MATCH" for r in reports) and not counts.get("BLOCKED") and not counts.get("PARTIAL")
    return {"status":"RESEARCH_PARITY_MATCH" if exact else "PARITY_NOT_ESTABLISHED",
            "activationAuthorized":False,"ordersEnabled":False,
            "scope":"fixed research universe; no historical constituent certification",
            "tolerances":{"rsi":rsi_tol,"entryPrice":price_tol},"coverage":counts,
            "strategies":{k:dict(v) for k,v in stats.items()},"rows":reports}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--reference",required=True,type=Path)
    p.add_argument("--bundle",required=True,type=Path)
    p.add_argument("--asof",required=True,type=iso)
    p.add_argument("--output",required=True,type=Path)
    a=p.parse_args()
    exp=reference(a.reference)
    if any(v["entryDate"]>a.asof for v in exp.values()):
        raise SystemExit("reference entry beyond cutoff")
    start=min(k[3] for k in exp);end=max(k[3] for k in exp)
    bundle=json.loads(a.bundle.read_text(encoding="utf-8"))
    obs,cov,counts=replay(bundle,start,end,a.asof)
    result=compare(exp,obs,cov,counts)
    result.update({"from":start,"through":end,"asof":a.asof,
                   "referenceSha256":hashlib.sha256(a.reference.read_bytes()).hexdigest(),
                   "bundleSha256":hashlib.sha256(a.bundle.read_bytes()).hexdigest()})
    atomic(a.output,result)
    print(json.dumps({k:v for k,v in result.items() if k!="rows"},indent=2))
    if result["status"]!="RESEARCH_PARITY_MATCH":
        raise SystemExit(2)

if __name__=="__main__":
    main()
