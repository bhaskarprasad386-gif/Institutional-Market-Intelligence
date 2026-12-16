"""Strict benchmark calendar alignment before RSI/RS positional research.

Missing stock or benchmark dates are never forward-filled. Raw prices and
unreviewed sources remain ineligible; this is not a certification service.
"""
import csv
from collections import Counter
from datetime import date
from decimal import Decimal

def _price(x):
    n=Decimal(str(x))
    if not n.is_finite() or n<=0:raise ValueError("Invalid price")
    return n

def _load(path,required,key_fields):
    result={}
    with open(path,newline="",encoding="utf-8-sig") as f:
        reader=csv.DictReader(f)
        if not set(required).issubset(reader.fieldnames or []):
            raise ValueError("Missing required columns")
        for row in reader:
            key=tuple(row[k].strip() for k in key_fields)
            if key in result:raise ValueError("Duplicate date/key "+str(key))
            result[key]=row
    return result

def align_adjusted_stock(stock_csv,benchmark_csv,*,symbol,min_sessions=75,
                         require_full_stock_coverage=True):
    if min_sessions<2 or not symbol:raise ValueError("Invalid minimum sessions/symbol")
    stocks=_load(stock_csv,("symbol","date","open","high","low","close","adjusted"),
                 ("symbol","date"))
    benchmark=_load(benchmark_csv,("date","close"),("date",))
    target={k[1]:v for k,v in stocks.items() if k[0]==symbol}
    if not target:raise ValueError("No stock sessions")
    dates=sorted(set(target)|{k[0] for k in benchmark})
    rows=[];missing_benchmark=[];missing_stock=[]
    for day in dates:
        date.fromisoformat(day)
        s=target.get(day);b=benchmark.get((day,))
        if s is None:
            missing_stock.append(day);continue
        if b is None:
            missing_benchmark.append(day);continue
        if s["adjusted"].strip().lower() not in ("true","yes","1"):
            raise ValueError("Unadjusted OHLC cannot enter RSI")
        p=[_price(s[k]) for k in ("open","high","low","close")]
        if not(p[2]<=p[0]<=p[1] and p[2]<=p[3]<=p[1]):
            raise ValueError("Invalid adjusted OHLC")
        bc=_price(b["close"])
        rows.append({"date":day,"open":float(p[0]),"high":float(p[1]),
                     "low":float(p[2]),"close":float(p[3]),"benchmark_close":float(bc)})
    reasons=[]
    if len(rows)<min_sessions:reasons.append("INSUFFICIENT_ALIGNED_SESSIONS")
    if missing_benchmark:reasons.append("STOCK_SESSIONS_WITHOUT_BENCHMARK")
    if require_full_stock_coverage and missing_stock:
        reasons.append("BENCHMARK_SESSIONS_WITHOUT_STOCK")
    return {"eligible":not reasons,"symbol":symbol,"aligned_sessions":len(rows),
            "stock_only_dates":missing_benchmark[:20],
            "benchmark_only_dates":missing_stock[:20],
            "stock_only_count":len(missing_benchmark),
            "benchmark_only_count":len(missing_stock),
            "reasons":reasons,"rows":rows if not reasons else [],
            "limitations":["Stock delisting and historical universe must be reviewed",
                           "Input adjustment provenance must be independently verified"]}
