"""Offline historical recovery inventory: exact missing sessions and coverage.

This script makes no network requests, does not infer holidays, and does
not download or redistribute market data. Dates come from the existing
F&O archive index. The filenames are acquisition hints, not verified URLs.
"""
import argparse
import json
from pathlib import Path
from datetime import date
try:
    from .positional_backtest import load
    from .positional_data_audit import valid
    from .import_positional_archives import private_root
except ImportError:
    from positional_backtest import load
    from positional_data_audit import valid
    from import_positional_archives import private_root

def plan(days,cash,futures,option_dates):
    if len(days)!=len(cash) or len(days)!=len(futures) or days!=sorted(set(days)):
        raise ValueError("Invalid archive alignment")
    rows=[]
    for d,c,f in zip(days,cash,futures):
        day=date.fromisoformat(d)
        n=len(f)
        matched=set(f)&set(c)
        complete=0
        for symbol in matched:
            o,h,l,p=(c[symbol].get(k) for k in ("open","high","low","close"))
            if all(valid(x) for x in (o,h,l,p)) and l<=min(o,p)<=max(o,p)<=h:
                complete+=1
        needs_cash=bool(n and complete<n)
        needs_options=d not in option_dates
        if needs_cash or needs_options:
            rows.append(dict(market_date=d,futures_stocks=n,matched_cash_stocks=len(matched),
                complete_ohlc_stocks=complete,missing_ohlc_stocks=n-complete,
                cash_required=needs_cash,options_file_required=needs_options,
                cash_filename="sec_bhavdata_full_"+day.strftime("%d%m%Y")+".csv" if needs_cash else None,
                fo_filename_hints=["BhavCopy_NSE_FO_0_0_0_"+day.strftime("%Y%m%d")+"_F_0000.csv.zip",
                    "fo"+day.strftime("%d%b%Y").upper()+"bhav.csv.zip"] if needs_options else []))
    return dict(sessions=len(days),cash_recovery_sessions=sum(r["cash_required"] for r in rows),
        missing_options_file_sessions=sum(r["options_file_required"] for r in rows),
        matched_futures_stock_days=sum(len(f) for f in futures),missing_ohlc_stock_days=sum(r["missing_ohlc_stocks"] for r in rows),
        source_pages={"cash":"https://www.nseindia.com/all-reports","fo":"https://www.nseindia.com/all-reports-derivatives"},
        limitations="Options file existence is not usable option coverage. Only existing F&O sessions; no claim of complete exchange calendar. Obtain data with appropriate authorization; raw files remain private.",
        missing_sessions=rows)

def option_inventory(root,days):
    usable=set();invalid=[]
    for d in days:
        p=root/"nse-options-history"/(d+".json")
        if not p.exists():continue
        try:
            x=json.loads(p.read_text())
            rows=x["rows"]
            if x["marketDate"]!=d or not isinstance(rows,list) or not rows:
                raise ValueError("Missing/mismatched option observations")
            if any(r.get("tradeDate")!=d for r in rows) or not any(r.get("instrumentType") in ("STO","OPTSTK") for r in rows):
                raise ValueError("Wrong date or no stock option records")
            usable.add(d)
        except (OSError,ValueError,KeyError,TypeError,AttributeError):invalid.append(d)
    return usable,invalid

def build(root):
    days,futures,cash,_=load(root)
    present,invalid=option_inventory(root,days)
    result=plan(days,cash,futures,present)
    result["invalid_options_file_dates"]=invalid
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path("public/data"))
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    private_root(a.output)
    result=build(a.root)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    tmp=a.output.with_suffix(a.output.suffix+".tmp")
    tmp.write_text(json.dumps(result,indent=2,allow_nan=False))
    tmp.replace(a.output)
    print(json.dumps({k:v for k,v in result.items() if k!="missing_sessions"}))
