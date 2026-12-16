#!/usr/bin/env python3
"""Bounded, resumable NSE official index EOD collection; never infer missing closes."""
import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import math
import time
import urllib.request
from pathlib import Path

ROOT=Path("public/data/nse-index-eod")
CASH=Path("public/data/nse-cash-delivery")
BASE="https://nsearchives.nseindia.com/content/indices"
HEADERS={"User-Agent":"Mozilla/5.0","Accept":"text/csv,application/octet-stream","Referer":"https://www.nseindia.com/"}

def source_url(date):
    return BASE+"/ind_close_all_"+dt.date.fromisoformat(date).strftime("%d%m%Y")+".csv"

def atomic(path, obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(".tmp")
    temp.write_text(json.dumps(obj,allow_nan=False,separators=(",",":")),encoding="utf-8")
    temp.replace(path)

def date_value(s):
    for fmt in ("%d-%m-%Y","%d/%m/%Y","%d-%b-%Y","%Y-%m-%d"):
        try:
            return dt.datetime.strptime(s.strip(),fmt).date().isoformat()
        except ValueError:
            pass
    raise ValueError("invalid index date")

def parse(raw, expected):
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    values={}
    for row in reader:
        r={str(k or "").strip().lower():str(v or "").strip() for k,v in row.items()}
        name=r.get("index name","").upper()
        if not name:
            raise ValueError("missing index name")
        if date_value(r.get("index date",""))!=expected:
            raise ValueError("index date mismatch")
        if name in values:
            raise ValueError("duplicate index: "+name)
        v=float(r["closing index value"].replace(",",""))
        if not math.isfinite(v) or v<=0:
            raise ValueError("invalid index close")
        values[name]=v
    if "NIFTY 50" not in values or len(values)<10:
        raise ValueError("incomplete index report")
    return values

def validate_archive(payload,date):
    if payload.get("marketDate")!=date or payload.get("sourceUrl")!=source_url(date):
        raise ValueError("index archive provenance mismatch")
    values=payload["indices"]
    if "NIFTY 50" not in values or len(values)<10 or not payload.get("sha256") or not payload.get("retrievedAt"):
        raise ValueError("index archive incomplete")
    if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or v<=0 for v in values.values()):
        raise ValueError("invalid index archive close")
    return values

def read_archive(date,root=ROOT):
    return validate_archive(json.loads((root/(date+".json")).read_text(encoding="utf-8")),date)

def load_indices(sessions,asof,root=ROOT):
    out={}
    for date in [s for s in sessions if s<=asof][-85:]:
        try:
            values=read_archive(date,root)
        except (OSError,ValueError,KeyError,TypeError):
            continue
        for name,v in values.items():
            out.setdefault(name,{})[date]=v
    return out

def plan(dates,limit,window,root=ROOT):
    wanted=sorted(set(dates),reverse=True)[:window]
    missing=[]
    for d in wanted:
        try:
            read_archive(d,root)
        except (OSError,ValueError,KeyError,TypeError):
            missing.append(d)
    return missing[:limit]

def fetch(date):
    req=urllib.request.Request(source_url(date),headers=HEADERS)
    with urllib.request.urlopen(req,timeout=12) as response:
        if response.geturl()!=source_url(date):
            raise ValueError("unexpected archive redirect")
        raw=response.read(2_000_001)
    if len(raw)>2_000_000:
        raise ValueError("oversized report")
    return {"marketDate":date,"sourceUrl":source_url(date),"retrievedAt":dt.datetime.now(dt.timezone.utc).isoformat(),
            "sha256":hashlib.sha256(raw).hexdigest(),"indices":parse(raw,date)}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--limit",type=int,default=6,choices=range(1,31))
    p.add_argument("--window",type=int,default=100,choices=range(61,1001))
    args=p.parse_args()
    dates=sorted(x.stem for x in CASH.glob("????-??-??.json"))
    errors={}
    for date in plan(dates,args.limit,args.window):
        try:
            atomic(ROOT/(date+".json"),fetch(date))
        except (OSError,ValueError,KeyError,TypeError) as exc:
            errors[date]=str(exc)[:300]
        time.sleep(0.5)
    missing=plan(dates,args.window,args.window)
    atomic(ROOT/"coverage.json",{"marketDate":max(dates,default=None),"expectedCashSessions":min(len(dates),args.window),
          "available":min(len(dates),args.window)-len(missing),"missing":missing,"fetchErrors":errors,
          "status":"PARTIAL" if missing or not dates else "COMPLETE",
          "generatedAt":dt.datetime.now(dt.timezone.utc).isoformat()})
    print("Index archive coverage:",min(len(dates),args.window)-len(missing),"/",min(len(dates),args.window),"missing",len(missing))

if __name__=="__main__":
    main()
