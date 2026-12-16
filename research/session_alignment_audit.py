"""Audit stock/benchmark session alignment before any positional backtest.

Does not forward-fill missing benchmark prices or invent absent stock bars.
Rejects duplicate sessions and reports gaps separately for both sources.
"""
import csv
from datetime import date
from math import isfinite
from pathlib import Path

def _load(path,required):
    with Path(path).open(newline="",encoding="utf-8-sig") as f:
        reader=csv.DictReader(f)
        if not set(required).issubset(reader.fieldnames or []):
            raise ValueError("Missing required columns")
        return list(reader)

def audit_sessions(stock_csv,benchmark_csv,*,symbol):
    stock=_load(stock_csv,("date","symbol","open","high","low","close","adjusted"))
    bench=_load(benchmark_csv,("date","close"))
    stock_dates=set();bench_dates=set();errors=[]
    for row in stock:
        if row["symbol"]!=symbol:
            continue
        d=date.fromisoformat(row["date"]).isoformat()
        if d in stock_dates:
            errors.append("DUPLICATE_STOCK_SESSION:"+d)
        stock_dates.add(d)
        if row["adjusted"].strip().lower() not in ("true","1"):
            errors.append("UNADJUSTED_STOCK:"+d)
        o,h,l,c=(float(row[k]) for k in ("open","high","low","close"))
        if not all(isfinite(v) and v>0 for v in (o,h,l,c)) or not(l<=o<=h and l<=c<=h):
            errors.append("BAD_STOCK_OHLC:"+d)
    for row in bench:
        d=date.fromisoformat(row["date"]).isoformat()
        if d in bench_dates:
            errors.append("DUPLICATE_BENCHMARK_SESSION:"+d)
        bench_dates.add(d)
        close=float(row["close"])
        if not isfinite(close) or close<=0:
            errors.append("BAD_BENCHMARK_CLOSE:"+d)
    if not stock_dates:
        errors.append("NO_STOCK_SESSIONS")
    if not bench_dates:
        errors.append("NO_BENCHMARK_SESSIONS")
    missing_stock=sorted(bench_dates-stock_dates)
    missing_benchmark=sorted(stock_dates-bench_dates)
    if missing_stock:
        errors.append("MISSING_STOCK_SESSIONS")
    if missing_benchmark:
        errors.append("MISSING_BENCHMARK_SESSIONS")
    return {"eligible":not errors,"symbol":symbol,
            "stock_sessions":len(stock_dates),"benchmark_sessions":len(bench_dates),
            "aligned_sessions":len(stock_dates & bench_dates),
            "missing_stock_dates":missing_stock,
            "missing_benchmark_dates":missing_benchmark,
            "errors":errors,"forward_filled":False,
            "warning":"Corporate-action provenance must be verified separately"}

if __name__=="__main__":
    import argparse,json
    p=argparse.ArgumentParser()
    p.add_argument("--stock-csv",required=True)
    p.add_argument("--benchmark-csv",required=True)
    p.add_argument("--symbol",required=True)
    a=p.parse_args()
    print(json.dumps(audit_sessions(a.stock_csv,a.benchmark_csv,symbol=a.symbol),indent=2))
