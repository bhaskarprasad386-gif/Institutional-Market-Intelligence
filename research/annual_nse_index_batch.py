"""Stream original INDEX_YYYY ZIPs and enforce NIFTY 50 session integrity.

Index archives contain weekend debt-index rows; only exact NIFTY 50
sessions are exported. No forward filling or synthetic prices.
"""
import argparse
import csv
import hashlib
import io
import json
import zipfile
from datetime import datetime
from decimal import Decimal
from pathlib import Path

def _positive(value):
    n=Decimal(value.replace(",","").strip())
    if not n.is_finite() or n<=0:raise ValueError("Invalid index OHLC")
    return n

def import_nifty_year(path,year):
    member=f"INDEX_{year}/INDEX_{year}_YEARLY.csv"
    result={};total=0
    with zipfile.ZipFile(path) as z:
        info=z.getinfo(member)
        if info.file_size>50_000_000:raise ValueError("Unexpectedly large index archive")
        with z.open(info) as stream:
            for row in csv.DictReader(io.TextIOWrapper(stream,encoding="utf-8-sig",newline="")):
                total+=1
                if row["Index"].strip().upper()!="NIFTY 50":continue
                day=datetime.strptime(row["Date"].strip().upper(),"%d-%b-%y").date()
                if day.year!=year:raise ValueError("Benchmark year mismatch")
                key=day.isoformat()
                if key in result:raise ValueError("Duplicate NIFTY 50 session "+key)
                o,h,l,c=(_positive(row[k]) for k in ("Open","High","Low","Close"))
                if not(l<=o<=h and l<=c<=h):raise ValueError("Invalid NIFTY 50 candle")
                result[key]={"date":key,"open":str(o),"high":str(h),"low":str(l),"close":str(c)}
    if not result:raise ValueError("No NIFTY 50 sessions")
    digest=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    return {"year":year,"archive_sha256":digest,"source_rows":total,
            "sessions":len(result),"rows":[result[k] for k in sorted(result)]}

def combine_index_years(archives):
    by_date={};summaries=[]
    for year,path in sorted(archives.items()):
        report=import_nifty_year(path,year)
        summaries.append({k:report[k] for k in ("year","archive_sha256","source_rows","sessions")})
        for row in report["rows"]:
            if row["date"] in by_date:raise ValueError("Overlapping benchmark dates")
            by_date[row["date"]]=row
    return {"source_archives":summaries,"rows":[by_date[k] for k in sorted(by_date)],
            "sessions":len(by_date),"source_verified":False}

def write_benchmark(report,path):
    with open(path,"w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=("date","close"))
        w.writeheader()
        for r in report["rows"]:w.writerow({"date":r["date"],"close":r["close"]})

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--archive",action="append",required=True,help="YEAR=path")
    p.add_argument("--output",required=True)
    p.add_argument("--audit-json",required=True)
    a=p.parse_args();archives={}
    for item in a.archive:
        year,path=item.split("=",1)
        if int(year) in archives:raise ValueError("Duplicate year")
        archives[int(year)]=path
    report=combine_index_years(archives)
    write_benchmark(report,a.output)
    Path(a.audit_json).write_text(json.dumps({k:v for k,v in report.items() if k!="rows"},indent=2)+"\n")
    print(json.dumps({"sessions":report["sessions"],"source_verified":False}))
