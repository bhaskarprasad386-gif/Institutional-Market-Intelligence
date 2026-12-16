#!/usr/bin/env python3
"""Import official NSE corporate-action CSV evidence for review, never auto-approve."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
from fetch_cash_delivery import parse_date, pick
from positional_review import official, iso
from fetch_positional_indices import atomic

def parse_candidates(raw, symbols, source, start, end):
    if not official(source) or iso(start)>iso(end):
        raise ValueError("invalid declared source or range")
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if not reader.fieldnames or not {"symbol","purpose","exdate"} <= {"".join(c for c in k.lower() if c.isalnum()) for k in reader.fieldnames}:
        raise ValueError("corporate action CSV headers missing")
    result=[]
    seen=set()
    for row in reader:
        symbol=pick(row,"SYMBOL").upper()
        if symbol not in symbols:
            continue
        date=parse_date(pick(row,"EX-DATE","EX DATE"))
        purpose=pick(row,"PURPOSE")
        if not date or not purpose or not start<=date<=end:
            raise ValueError("invalid action date or purpose")
        key=(symbol,date,purpose)
        if key in seen:
            continue
        seen.add(key)
        result.append({"symbol":symbol,"date":date,"purpose":purpose,"status":"REVIEW_REQUIRED"})
    return {"sourceUrl":source,"declaredFrom":start,"declaredThrough":end,"sha256":hashlib.sha256(raw).hexdigest(),
            "coverageVerified":False,"status":"REVIEW_REQUIRED","events":sorted(result,key=lambda x:(x["symbol"],x["date"],x["purpose"]))}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("csv",type=Path)
    p.add_argument("--source",required=True)
    p.add_argument("--from-date",required=True)
    p.add_argument("--through",required=True)
    p.add_argument("--output",type=Path,default=Path("config/positional-action-candidates.json"))
    a=p.parse_args()
    symbols={s["symbol"] for s in json.loads(Path("public/data/nifty50-constituents.json").read_text())["stocks"]}
    atomic(a.output,parse_candidates(a.csv.read_bytes(),symbols,a.source,a.from_date,a.through))
    print("Corporate action evidence imported; review required. No coverage certification or signals enabled.")

if __name__=="__main__":
    main()
