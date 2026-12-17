"""Normalize NSE CM UDiFF-style cash bhavcopy into unadjusted stock OHLC.

This parser never marks raw exchange OHLC as corporate-action-adjusted.
Input is an already-downloaded official CSV (or extracted CSV from ZIP).
A separate verified adjustment stage is required before backtesting.
"""
import csv
from datetime import date
from math import isfinite
from pathlib import Path

FIELDS={"date":"TradDt","symbol":"TckrSymb","series":"SctySrs",
        "open":"OpnPric","high":"HghPric","low":"LwPric","close":"ClsPric"}

def parse_cm_bhavcopy(path,*,symbol=None):
    with Path(path).open(newline="",encoding="utf-8-sig") as f:
        reader=csv.DictReader(f)
        missing=set(FIELDS.values())-set(reader.fieldnames or [])
        if missing:
            raise ValueError("Unsupported CM bhavcopy schema: "+",".join(sorted(missing)))
        rows=[];seen=set()
        for raw in reader:
            if raw["SctySrs"]!="EQ":
                continue
            sym=raw["TckrSymb"].strip()
            if symbol is not None and sym!=symbol:
                continue
            if not sym:
                raise ValueError("Blank EQ symbol")
            day=date.fromisoformat(raw["TradDt"].strip()).isoformat()
            key=(day,sym)
            if key in seen:
                raise ValueError("Duplicate symbol-date in bhavcopy")
            seen.add(key)
            values=[float(raw[FIELDS[k]]) for k in ("open","high","low","close")]
            o,h,l,c=values
            if not all(isfinite(v) and v>0 for v in values) or not(l<=o<=h and l<=c<=h):
                raise ValueError("Invalid OHLC for "+sym+" "+day)
            rows.append({"date":day,"symbol":sym,"open":o,"high":h,
                         "low":l,"close":c,"adjusted":False,
                         "source_format":"NSE_CM_UDIFF_RAW"})
    return sorted(rows,key=lambda x:(x["date"],x["symbol"]))

def write_raw_csv(rows,path):
    columns=("date","symbol","open","high","low","close","adjusted","source_format")
    with Path(path).open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=columns)
        w.writeheader()
        w.writerows(rows)

if __name__=="__main__":
    import argparse,json
    p=argparse.ArgumentParser()
    p.add_argument("input_csv")
    p.add_argument("--symbol")
    p.add_argument("--output",required=True)
    a=p.parse_args()
    rows=parse_cm_bhavcopy(a.input_csv,symbol=a.symbol)
    write_raw_csv(rows,a.output)
    print(json.dumps({"rows":len(rows),"adjusted":False,
                      "warning":"Raw exchange prices are not eligible for verified backtesting"}))
