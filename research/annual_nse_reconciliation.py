"""Fail-closed reconciliation of legacy annual NSE EQ ZIP against independent daily OHLC.

The reference must be independently sourced and approved; a matching row is
not certified merely because it agrees with another row in the same ZIP.
No automatic volume-based selection or corporate-action adjustment.
"""
import argparse
import csv
import hashlib
import io
import json
import zipfile
from collections import Counter,defaultdict
from datetime import datetime
from decimal import Decimal,InvalidOperation
from pathlib import Path

OHLC=("open","high","low","close")
LEGACY=("OPENING PRICE","HIGH PRICE","LOW PRICE","CLOSING PRICE")
def decimal(v):
    try:
        x=Decimal(str(v).replace(",","").strip())
        if not x.is_finite() or x<=0: raise ValueError("Nonpositive/nonfinite price")
        return x
    except InvalidOperation as exc:
        raise ValueError("Invalid price") from exc

def iso_date(v):
    v=v.strip()
    if len(v)==10 and v[4]=="-": return datetime.strptime(v,"%Y-%m-%d").date().isoformat()
    return datetime.strptime(v.upper(),"%d-%b-%y").date().isoformat()

def ohlc(values):
    p=tuple(decimal(x) for x in values)
    if not(p[2]<=p[0]<=p[1] and p[2]<=p[3]<=p[1]):
        raise ValueError("Invalid OHLC")
    return p

def file_hash(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""): h.update(block)
    return h.hexdigest()

def load_reference(path):
    """CSV columns symbol,date,open,high,low,close,source_id,approved."""
    out={}
    with open(path,encoding="utf-8-sig",newline="") as f:
        for row in csv.DictReader(f):
            key=(row["symbol"].strip(),iso_date(row["date"]))
            if key in out: raise ValueError("Duplicate independent reference "+str(key))
            if row["approved"].strip().lower() not in ("true","yes","1"):
                raise ValueError("Reference not explicitly approved "+str(key))
            if not row["source_id"].strip():
                raise ValueError("Missing independent source ID")
            out[key]={"prices":ohlc(row[k] for k in OHLC),
                      "source_id":row["source_id"].strip()}
    return out

def reconcile(annual_zip,year,reference_csv,*,max_examples=15):
    reference=load_reference(reference_csv)
    member=f"EQUITY_{year}/EQUITY_{year}_YEARLY.csv"
    groups=defaultdict(list)
    with zipfile.ZipFile(annual_zip) as z:
        info=z.getinfo(member)
        if info.file_size>200_000_000: raise ValueError("Archive exceeds safety limit")
        with z.open(info) as stream:
            for row in csv.DictReader(io.TextIOWrapper(stream,encoding="utf-8-sig",newline="")):
                if row["SERIES"].strip()!="EQ": continue
                key=(row["SYMBOL"].strip(),iso_date(row["TIMESTAMP"]))
                if int(key[1][:4])!=year: raise ValueError("Archive year mismatch")
                groups[key].append(ohlc(row[k] for k in LEGACY))
    statuses=Counter();examples=[];verified=[]
    for key,records in sorted(groups.items()):
        distinct=set(records);ref=reference.get(key)
        if ref is None:
            status="MISSING_REFERENCE"
        elif ref["prices"] not in distinct:
            status="REFERENCE_MISMATCH"
        elif len(distinct)==1:
            status="VERIFIED_IDENTICAL"
        else:
            status="VERIFIED_CONFLICT_RESOLVED"
        statuses[status]+=1
        if status.startswith("VERIFIED"):
            p=ref["prices"]
            verified.append({"symbol":key[0],"date":key[1],
                             **{k:str(v) for k,v in zip(OHLC,p)},
                             "source_id":ref["source_id"],"raw_unadjusted":True})
        elif len(examples)<max_examples:
            examples.append({"symbol":key[0],"date":key[1],"status":status,
                             "distinct_archive_ohlc":len(distinct)})
    unknown=set(reference)-set(groups)
    if unknown: statuses["REFERENCE_NOT_IN_ARCHIVE"]=len(unknown)
    report={"year":year,"archive_sha256":file_hash(annual_zip),
            "reference_sha256":file_hash(reference_csv),
            "stock_sessions":len(groups),"status_counts":dict(statuses),
            "verified_sessions":len(verified),"unresolved_sessions":
            statuses["MISSING_REFERENCE"]+statuses["REFERENCE_MISMATCH"],
            "reference_not_in_archive":len(unknown),
            "examples":examples,
            "note":"Approved reference provenance is asserted by input, not independently certified."}
    return report,verified

def main():
    p=argparse.ArgumentParser()
    p.add_argument("annual_zip");p.add_argument("reference_csv")
    p.add_argument("--year",type=int,required=True)
    p.add_argument("--output-dir",required=True)
    a=p.parse_args()
    report,rows=reconcile(a.annual_zip,a.year,a.reference_csv)
    dest=Path(a.output_dir);dest.mkdir(parents=True,exist_ok=True)
    (dest/f"equity_reconciliation_{a.year}.json").write_text(
        json.dumps(report,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    with (dest/f"equity_verified_{a.year}.csv").open("w",newline="",encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=["symbol","date",*OHLC,"source_id","raw_unadjusted"])
        writer.writeheader();writer.writerows(rows)
    print(json.dumps(report,indent=2))
if __name__=="__main__":main()
