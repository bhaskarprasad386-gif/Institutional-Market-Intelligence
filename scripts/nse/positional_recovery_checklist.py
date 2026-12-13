"""Produce an operator download checklist from actual archive gaps.
Never fetches files, never labels an unreviewed URL as available.
"""
import argparse,json
from pathlib import Path
try:
    from .positional_recovery_plan import build as inventory
    from .import_positional_archives import archive_day,atomic_json,private_root
    from .positional_calendar_integrity import compare
except ImportError:
    from positional_recovery_plan import build as inventory
    from import_positional_archives import archive_day,atomic_json,private_root
    from positional_calendar_integrity import compare
def build(plan,raw,blocked=False,missing_calendar_dates=()):
    jobs={}
    def add(d,kind,reason):
        key=(d,kind)
        if key not in jobs:jobs[key]=set()
        jobs[key].add(reason)
    for r in plan["missing_sessions"]:
        d=r["market_date"]
        if r["cash_required"]:add(d,"cash","CASH_OHLC_GAP")
        if r["options_file_required"]:add(d,"fo","OPTIONS_FILE_GAP")
    for d in missing_calendar_dates:
        add(d,"cash","MISSING_SESSION")
        add(d,"fo","MISSING_SESSION")
    existing={}
    for kind in ("cash","fo"):
        folder=raw/kind
        if folder.is_symlink():raise ValueError("Raw folder symlink unsupported")
        for p in folder.glob("*"):
            if p.is_symlink():raise ValueError("Raw file symlink unsupported")
            if not p.is_file():continue
            try:d=archive_day(p,kind)
            except ValueError:continue
            existing.setdefault((d,kind),[]).append(p.name)
    out=[]
    for (d,kind),reasons in sorted(jobs.items(),reverse=True):
        y,m,dd=d.split("-")
        legacy=kind=="fo" and d<"2024-07-08"
        from datetime import date
        name=("sec_bhavdata_full_"+dd+m+y+".csv" if kind=="cash" else
            "fo"+date.fromisoformat(d).strftime("%d%b%Y").upper()+"bhav.csv.zip" if legacy else
            "BhavCopy_NSE_FO_0_0_0_"+y+m+dd+"_F_0000.csv.zip")
        present=sorted(existing.get((d,kind),[]))
        state=("DUPLICATE_RAW_REVIEW" if len(present)>1 else "LOCAL_RAW_IMPORT_OR_REVIEW" if present else
            "LEGACY_OFFLINE_REQUIRED" if legacy else "SOURCE_ACCESS_REVIEW_REQUIRED" if blocked else "AUTHORIZED_DOWNLOAD_REQUIRED")
        out.append(dict(market_date=d,kind=kind,expected_filename=name,local_files=present,
            reasons=sorted(reasons),status=state,report_page=plan["source_pages"]["cash" if kind=="cash" else "fo"]))
    from collections import Counter
    return dict(status="OFFLINE_RECOVERY_CHECKLIST",jobs=out,job_counts=dict(Counter(r["status"] for r in out)),
        requests=0,source_access_blocked=blocked,production_certified=False,
        limitations="Filename hints only; local presence is not validation. Exchange access and permitted use must be confirmed. Calendar dates require reviewed evidence.")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workspace",type=Path,required=True);p.add_argument("--calendar",type=Path)
    a=p.parse_args();w=a.workspace;private_root(w)
    root=w/"normalized";plan=inventory(root)
    missing=[]
    if a.calendar:
        idx=json.loads((root/"nse-fo-history/index.json").read_text())
        missing=compare(json.loads(a.calendar.read_text()),[r["marketDate"] for r in idx["dates"]])["missing_sessions"]
    result=build(plan,w/"raw",(w/"source-access-block.json").exists(),missing)
    output=w/"reports/recovery-checklist.json"
    if not output.parent.is_dir():p.error("Initialize private workspace first")
    atomic_json(output,result)
    print(json.dumps({k:v for k,v in result.items() if k!="jobs"},indent=2))
if __name__=="__main__":main()
