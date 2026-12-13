"""Offline import of reviewed, normalized disclosed bulk/block deal batches.

No network fetch or automatic institutional/promoter identification.
Input is a reviewed manifest plus normalized CSV; SHA-256 binds the review
to its exact bytes. The upstream review assertion is not independently
verified by this importer. Output remains private by default.
"""
import argparse,csv,hashlib,io,json,re
from collections import defaultdict
from datetime import date,timedelta,timezone
from decimal import Decimal,InvalidOperation
from pathlib import Path
from urllib.parse import urlparse
try:
    from .positional_catalysts import time
except ImportError:
    from positional_catalysts import time

IST=timezone(timedelta(hours=5,minutes=30))
MAX_BYTES=8*1024*1024
COLUMNS={"record_id","trade_date","symbol","client","side","quantity","price_inr"}
def amount(value,integer=False):
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,4})?",value or ""):raise ValueError("Invalid numeric value")
    d=Decimal(value)
    if d<=0 or d>Decimal("1000000000000") or integer and d!=d.to_integral_value():raise ValueError("Out-of-range value")
    return d

def convert(payload,manifest,asof):
    cutoff=time(asof)
    if len(payload)>MAX_BYTES:raise ValueError("Batch too large")
    if manifest.get("verified") is not True or manifest.get("complete_disclosure_scope") is not True:
        raise ValueError("Reviewed complete disclosure scope required")
    if manifest.get("rights")!="PUBLIC_FACTS":raise ValueError("Authorized normalized facts required")
    if hashlib.sha256(payload).hexdigest()!=manifest.get("source_sha256"):raise ValueError("CSV digest mismatch")
    source=manifest["source_url"];u=urlparse(source)
    if u.scheme!="https" or u.hostname not in ("nseindia.com","www.nseindia.com","nsearchives.nseindia.com","nsearchives.nseindia.in") or u.username or u.password:
        raise ValueError("Unsupported source identity")
    kind=manifest.get("deal_type")
    if kind not in ("BULK","BLOCK"):raise ValueError("Unsupported deal type")
    day=date.fromisoformat(manifest["trade_date"])
    pub,obs=time(manifest["published_at"]),time(manifest["observed_at"])
    if not pub<=obs<=cutoff or pub.astimezone(IST).date()<day or day>cutoff.astimezone(IST).date():
        raise ValueError("Invalid availability chronology")
    reader=csv.DictReader(io.StringIO(payload.decode("utf-8-sig")))
    if not reader.fieldnames or len(reader.fieldnames)!=len(COLUMNS) or set(reader.fieldnames)!=COLUMNS:
        raise ValueError("Unexpected normalized CSV schema")
    seen=set();groups=defaultdict(lambda: [Decimal(0),Decimal(0),0])
    for r in reader:
        if None in r or any(v is None for v in r.values()):raise ValueError("Malformed row")
        rid=r["record_id"].strip()
        symbol=r["symbol"].strip()
        client=" ".join(r["client"].split())
        if not rid or rid in seen or not re.fullmatch(r"[A-Z0-9&_-]{1,40}",symbol) or not client or len(client)>200:
            raise ValueError("Invalid or duplicate transaction identity")
        seen.add(rid)
        if r["trade_date"]!=day.isoformat() or r["side"] not in ("BUY","SELL"):
            raise ValueError("Mixed dates or unknown side")
        value=amount(r["quantity"],True)*amount(r["price_inr"])
        a=groups[(symbol,client)]
        a[0 if r["side"]=="BUY" else 1]+=value;a[2]+=1
    if not seen:raise ValueError("Empty disclosure batch")
    records=[]
    for (symbol,actor),(buy,sell,count) in sorted(groups.items()):
        # Identity is scoped to one disclosed client, date, symbol and deal type.
        # Keep bulk/block separate: possible cross-report overlap is not summed.
        identity=json.dumps([day.isoformat(),kind,symbol,actor],separators=(",",":"))
        event=hashlib.sha256(identity.encode()).hexdigest()
        records.append(dict(kind="BULK_BLOCK_NET_PURCHASE",symbol=symbol,actor=actor,
            source="NSE_REVIEWED_"+kind,source_url=source,source_sha256=manifest["source_sha256"],
            event_id=event,metric=kind+"_DISCLOSED_NET_VALUE",period=day.isoformat(),unit="INR",
            published_at=manifest["published_at"],observed_at=manifest["observed_at"],
            rights="PUBLIC_FACTS",verified=True,transaction_basis="DISCLOSED_NET_BUY_MINUS_SELL",
            net_value=float(buy-sell),disclosed_buy_value=float(buy),disclosed_sell_value=float(sell),
            disclosure_rows=count,actor_classification="UNCLASSIFIED_DISCLOSED_CLIENT"))
    return dict(status="REVIEWED_NORMALIZED_DISCLOSURES",records=records,
        row_count=len(seen),production_certified=False,
        limitations="Upstream review assertion only. Net disclosed value is not total account flow. No institutional or promoter identity inferred. Bulk and block not combined.")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--csv",type=Path,required=True)
    p.add_argument("--manifest",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--asof",required=True)
    a=p.parse_args()
    if "public" in a.output.resolve().parts:p.error("Use private research storage")
    if a.csv.stat().st_size>MAX_BYTES:p.error("Batch too large")
    result=convert(a.csv.read_bytes(),json.loads(a.manifest.read_text()),a.asof)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,allow_nan=False,separators=(",",":"))
    print(json.dumps({"status":result["status"],"records":len(result["records"]),"row_count":result["row_count"]}))

if __name__=="__main__":main()
