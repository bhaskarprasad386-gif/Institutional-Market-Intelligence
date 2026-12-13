"""Prospective compact EOD intelligence archive.

Default workflow does not publish new historical data in a public repository.
Enable only with authorization covering storage and redistribution. No raw
option chains, source headlines, credentials, or backdated observations.
"""
import argparse
import hashlib
import json
import os
import re
import tempfile
from datetime import date,datetime,timezone,timedelta
from pathlib import Path
from math import isfinite

IST=timezone(timedelta(hours=5,minutes=30))
FIELDS=("pcr_change","oi_pcr","put_oi_change_pct","call_oi_change_pct",
        "atm_iv_pct","wing_skew_vol_points","iv_term_slope_vol_points")
ROLL_FIELDS=("roll_percentile","cost_percentile","roll_percentile_change")
REQUIRED=("sector-rotation-latest.json","sector-options-latest.json","sector-catalysts-latest.json","nse-fo-latest.json")

def timestamp(v):
    t=datetime.fromisoformat(v.replace("Z","+00:00"))
    if t.tzinfo is None:raise ValueError("Timezone required")
    return t

def digest(v):return isinstance(v,str) and re.fullmatch(r"[0-9a-f]{64}",v) is not None

def numeric(v):
    return v if isinstance(v,(int,float)) and not isinstance(v,bool) and isfinite(v) else None

def build(sector,options,manifest,now):
    day=sector.get("market_date");key=sector.get("membership_key");mode=sector.get("membership_mode")
    t=timestamp(now)
    if not day or not digest(key) or not mode:return None,"MISSING_COHORT"
    if date.fromisoformat(day)!=t.astimezone(IST).date():return None,"NOT_CURRENT_MARKET_DATE"
    if manifest.get("status") not in ("DEGRADED_RESEARCH","RESEARCH_READY") or manifest.get("market_date")!=day:return None,"READINESS_BLOCKED"
    if options.get("market_date")!=day or options.get("membership_key")!=key or options.get("membership_mode")!=mode:return None,"OPTIONS_COHORT_MISMATCH"
    if options.get("status") not in ("RESEARCH_ONLY","INSUFFICIENT_COVERAGE") or not options.get("stocks"):return None,"NO_OPTIONS_EVIDENCE"
    sha=options.get("source_sha256")
    if not digest(sha):return None,"MISSING_SOURCE_DIGEST"
    try:source_time=timestamp(options["source_observed_at"])
    except (ValueError,TypeError,KeyError,AttributeError):return None,"MISSING_SOURCE_OBSERVED_AT"
    if source_time>t or source_time.astimezone(IST).date().isoformat()!=day:return None,"SOURCE_OBSERVATION_DATE_MISMATCH"
    hashes=manifest.get("hashes",{})
    if not all(digest(hashes.get(p)) for p in (*REQUIRED,"nse-cash-delivery/"+day+".json")):return None,"MISSING_MANIFEST_HASHES"
    membership={}
    for name,x in sector.get("sectors",{}).items():
        for s in x.get("symbols",[]):
            if s in membership and membership[s]!=name:return None,"AMBIGUOUS_SECTOR"
            membership[s]=name
    rollover={}
    for name,rows in sector.get("stock_rollover",{}).get("sectors",{}).items():
        for row in rows:
            if membership.get(row["symbol"])==name:rollover[row["symbol"]]=row
    stocks={}
    for s,o in sorted(options["stocks"].items()):
        if s not in membership or o.get("lot_comparable") is not True:continue
        expiry=o.get("expiry")
        try:
            if date.fromisoformat(expiry)<date.fromisoformat(day):continue
        except (TypeError,ValueError):continue
        pairs=numeric(o.get("paired_strikes"))
        if pairs is None or pairs<3 or int(pairs)!=pairs:continue
        metrics={k:numeric(o.get(k)) for k in FIELDS}
        if any(metrics[k] is None for k in FIELDS[:4]) or metrics["oi_pcr"]<=0:continue
        if o.get("iv_model")!="BLACK76_EOD_ESTIMATE" or not metrics["atm_iv_pct"] or metrics["atm_iv_pct"]<=0:
            for k in FIELDS[4:]:metrics[k]=None
        r=rollover.get(s,{})
        roll={k:numeric(r.get(k)) for k in ROLL_FIELDS} if r.get("expiry")==expiry else None
        stocks[s]=dict(sector=membership[s],expiry=expiry,paired_strikes=int(pairs),**metrics,rollover=roll)
    if not stocks:return None,"NO_QUALITY_MATCHED_STOCKS"
    return dict(schema_version=1,market_date=day,observed_at=now,source_observed_at=options["source_observed_at"],
        source_sha256=sha,source_bundle_sha256={k:hashes[k] for k in (*REQUIRED,"nse-cash-delivery/"+day+".json")},
        membership_key=key,membership_mode=mode,stocks=stocks,production_certified=False,
        limitations="First successful same-day observation, not historical backfill. Derived EOD estimates only; no OI unit or directional verification."),"READY"

def persist(folder,record):
    folder.mkdir(parents=True,exist_ok=True)
    day=date.fromisoformat(record["market_date"]).isoformat()
    path=folder/(day+".json")
    if path.exists():return "FIRST_OBSERVATION_PRESERVED"
    payload=json.dumps(record,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    with tempfile.NamedTemporaryFile(dir=folder,delete=False) as f:
        temp=Path(f.name)
        f.write(payload);f.flush();os.fsync(f.fileno())
    try:
        try:os.link(temp,path)
        except FileExistsError:return "FIRST_OBSERVATION_PRESERVED"
    finally:temp.unlink(missing_ok=True)
    return "STORED"

def capture(root,folder,now,authorized=False,public_authorized=False):
    if not authorized:return dict(status="DISABLED_STORAGE_AUTHORIZATION_REQUIRED")
    if "public" in folder.resolve().parts and not public_authorized:
        raise ValueError("Public redistribution authorization required")
    manifest=json.loads((root/"sector-eod-readiness.json").read_text())
    day=manifest.get("market_date")
    if not day:return dict(status="READINESS_BLOCKED")
    date.fromisoformat(day)
    sources={}
    for p in (*REQUIRED,"nse-cash-delivery/"+day+".json"):
        raw=(root/p).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=manifest.get("hashes",{}).get(p):
            return dict(status="MANIFEST_HASH_MISMATCH",file=p)
        sources[p]=json.loads(raw)
    record,status=build(sources[REQUIRED[0]],sources[REQUIRED[1]],manifest,now)
    if not record:return dict(status=status)
    status=persist(folder,record)
    return dict(status=status,market_date=day,stock_count=len(record["stocks"]))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path("public/data"))
    p.add_argument("--archive",type=Path,required=True)
    p.add_argument("--authorize-storage",action="store_true")
    p.add_argument("--authorize-public-redistribution",action="store_true")
    a=p.parse_args()
    print(json.dumps(capture(a.root,a.archive,datetime.now(timezone.utc).isoformat(),
        a.authorize_storage,a.authorize_public_redistribution)))
