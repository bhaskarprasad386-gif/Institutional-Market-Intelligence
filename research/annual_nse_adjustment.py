"""Audited corporate-action adjustment with independent factor manifest.

Factors are cumulative price multipliers for dates STRICTLY BEFORE each
ex-date. Inputs must be explicitly approved; no inferred splits or dividends.
This produces research candidates, not exchange-certified adjusted prices.
"""
import csv
import hashlib
import json
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

def _decimal(x):
    v=Decimal(str(x))
    if not v.is_finite() or v<=0:raise ValueError("Nonpositive/nonfinite factor or price")
    return v

def _sha(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()

def build_adjusted(verified_csv,actions_csv,manifest_json,*,symbol):
    manifest=json.loads(Path(manifest_json).read_text(encoding="utf-8"))
    if manifest.get("schema_version")!=1 or manifest.get("symbol")!=symbol:
        raise ValueError("Unsupported manifest or symbol mismatch")
    for label,path in (("verified",verified_csv),("actions",actions_csv)):
        if manifest.get(label,{}).get("sha256")!=_sha(path):
            raise ValueError(label+" SHA256 mismatch")
        if not manifest[label].get("source_id") or manifest[label].get("reviewed") is not True:
            raise ValueError(label+" provenance/review missing")
    if manifest.get("corporate_action_method")!="pre_ex_date_price_multiplier":
        raise ValueError("Unknown adjustment convention")
    actions=[]
    with open(actions_csv,newline="",encoding="utf-8-sig") as f:
        reader=csv.DictReader(f)
        if not {"symbol","ex_date","price_factor","event_id","approved"}.issubset(reader.fieldnames or []):
            raise ValueError("Missing action fields")
        seen=set()
        for row in reader:
            if row["symbol"].strip()!=symbol:continue
            day=date.fromisoformat(row["ex_date"])
            event=row["event_id"].strip()
            if not event or (day,event) in seen or row["approved"].strip().lower() not in ("yes","true","1"):
                raise ValueError("Unapproved/duplicate corporate action")
            seen.add((day,event))
            actions.append((day,_decimal(row["price_factor"])))
    bars=[]
    with open(verified_csv,newline="",encoding="utf-8-sig") as f:
        reader=csv.DictReader(f)
        required={"symbol","date","open","high","low","close","source_id","raw_unadjusted"}
        if not required.issubset(reader.fieldnames or []):raise ValueError("Missing verified OHLC fields")
        seen=set()
        for row in reader:
            if row["symbol"].strip()!=symbol:continue
            d=date.fromisoformat(row["date"])
            if d in seen:raise ValueError("Duplicate stock session")
            seen.add(d)
            if row["raw_unadjusted"].strip().lower()!="true":
                raise ValueError("Expected unadjusted source; double adjustment prohibited")
            if not row["source_id"].strip():raise ValueError("Missing bar provenance")
            p=[_decimal(row[k]) for k in ("open","high","low","close")]
            if not(p[2]<=p[0]<=p[1] and p[2]<=p[3]<=p[1]):raise ValueError("Invalid OHLC")
            multiplier=Decimal(1)
            for ex,factor in actions:
                if d<ex:multiplier*=factor
            adj=[x*multiplier for x in p]
            bars.append({"symbol":symbol,"date":d.isoformat(),
                         **{k:str(v) for k,v in zip(("open","high","low","close"),adj)},
                         "adjusted":"true","adjustment_multiplier":str(multiplier),
                         "source_id":row["source_id"].strip()})
    bars.sort(key=lambda x:x["date"])
    return {"symbol":symbol,"bars":bars,"events":len(actions),
            "verified_sha256":_sha(verified_csv),"actions_sha256":_sha(actions_csv),
            "reviewed_input_only":True,
            "warning":"Manifest review is an assertion, not independent corporate-action certification."}

def write_adjusted(result,path):
    fields=["symbol","date","open","high","low","close","adjusted","adjustment_multiplier","source_id"]
    with open(path,"w",newline="",encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader();writer.writerows(result["bars"])
