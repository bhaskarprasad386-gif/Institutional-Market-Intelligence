"""Private full master shortlist from hash-matched EOD and reviewed disclosures.
No network, publication, automatic orders, or historical profitability claims.
Ownership evidence remains private; missing input cannot promote a candidate.
"""
import argparse,hashlib,json,os,tempfile
from collections import Counter
from pathlib import Path
try:
    from .positional_institutional_ownership import build as ownership
    from .positional_intelligence_archive import timestamp,IST,REQUIRED
    from .import_positional_archives import private_root
except ImportError:
    from positional_institutional_ownership import build as ownership
    from positional_intelligence_archive import timestamp,IST,REQUIRED
    from import_positional_archives import private_root

def build(sector,master,holdings,transactions,deals,asof):
    day=sector.get("market_date");key=sector.get("membership_key")
    matched=bool(day and key and master.get("status")=="RESEARCH_ONLY" and
        master.get("market_date")==day and master.get("membership_key")==key and
        master.get("asof")==asof and timestamp(asof).astimezone(IST).date().isoformat()==day)
    if not matched:return dict(status="UNMATCHED_EOD_BUNDLE",stocks={},production_certified=False)
    evidence=ownership(sector,holdings,transactions,deals,asof)
    out={};counts=Counter();duplicate=set()
    for name,rows in master.get("sectors",{}).items():
        cohort=set(sector.get("sectors",{}).get(name,{}).get("symbols",[]))
        for r in rows:
            s=r["symbol"]
            if s in out:duplicate.add(s);continue
            if s not in cohort:continue
            o=evidence.get("stocks",{}).get(s,{})
            state=o.get("status","MISSING_DISCLOSURES") if o.get("sector")==name else "MISSING_DISCLOSURES"
            reasons=[]
            if r.get("status")!="MASTER_RESEARCH_WATCH":reasons.append("MASTER_NOT_QUALIFIED")
            if r.get("breakout_quality_status")!="PASS":reasons.append("BREAKOUT_QUALITY_UNCONFIRMED")
            if state!="OWNERSHIP_ROLLOVER_RESEARCH_CONTEXT":reasons.append("OWNERSHIP_"+state)
            status=("CONFLICT" if state=="CONFLICT_CONTEXT" or r.get("status")=="CONFLICT" else
                "FULL_PRIVATE_RESEARCH_WATCH" if not reasons else "WATCH_ONLY")
            out[s]=dict(sector=name,status=status,master_status=r.get("status","MISSING"),
                ownership_status=state,breakout_quality_status=r.get("breakout_quality_status","MISSING"),
                reasons=reasons,production_eligible=False)
    for s in duplicate:
        out[s].update(status="CONFLICT",reasons=["DUPLICATE_MASTER_STOCK"])
    counts.update(r["status"] for r in out.values())
    return dict(status="PRIVATE_RESEARCH_ONLY",market_date=day,membership_key=key,asof=asof,
        stocks=out,counts=dict(counts),ownership_input_rejections={k:evidence.get(k,0) for k in
            ("ownership_rejected","transaction_rejected","deal_rejected")},production_certified=False,
        limitations="Quarterly ownership is delayed context, not actual current fund buying. Private reviewed disclosures only. No production eligibility, portfolio validation or automatic trade.")

def run(root,output,holdings,transactions,deals):
    private_root(output)
    if output.exists():raise ValueError("First private report already exists; choose a new path")
    manifest=json.loads((root/"sector-eod-readiness.json").read_text())
    if manifest.get("status") not in ("DEGRADED_RESEARCH","RESEARCH_READY"):raise ValueError("Readiness blocked")
    day=manifest["market_date"]
    from datetime import date
    if date.fromisoformat(day).isoformat()!=day:raise ValueError("Invalid date")
    data={}
    for p in (*REQUIRED,"nse-cash-delivery/"+day+".json"):
        raw=(root/p).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=manifest.get("hashes",{}).get(p):raise ValueError("Bundle hash mismatch: "+p)
        data[p]=json.loads(raw)
    sector=data[REQUIRED[0]];master=data[REQUIRED[2]].get("master_selection",{})
    asof=master["asof"]
    if timestamp(asof)>timestamp(manifest["observed_at"]):raise ValueError("Observation after readiness cutoff")
    result=build(sector,master,holdings,transactions,deals,asof)
    output.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    with tempfile.NamedTemporaryFile(dir=output.parent,mode="w",encoding="utf-8",delete=False) as f:
        tmp=Path(f.name);json.dump(result,f,allow_nan=False);f.flush();os.fsync(f.fileno())
    try:os.link(tmp,output)
    finally:tmp.unlink(missing_ok=True)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path("public/data"))
    p.add_argument("--output",type=Path,required=True)
    for k in ("holdings","transactions","deals"):p.add_argument("--"+k,type=Path,nargs="*",default=[])
    p.add_argument("--authorize-storage",action="store_true")
    a=p.parse_args()
    if not a.authorize_storage:p.error("Private storage authorization required")
    def read(paths):return [r for path in paths for r in json.loads(path.read_text())["records"]]
    result=run(a.root,a.output,read(a.holdings),read(a.transactions),read(a.deals))
    print(json.dumps({k:v for k,v in result.items() if k!="stocks"}))
if __name__=="__main__":main()
