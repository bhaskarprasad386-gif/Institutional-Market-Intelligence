"""Persistent offline recovery operation; no network or public publication.
Requires an explicitly initialized private workspace and operator authorization.
Safe for a separately installed scheduler after successful local acceptance.
"""
import argparse,json,os
from datetime import datetime,timezone
from pathlib import Path
try:
    from .positional_private_preflight import preflight
    from .positional_recovery_batch import run
    from .positional_recovery_plan import build as inventory
    from .positional_calendar_integrity import compare
    from .import_positional_archives import atomic_json
    from .positional_storage_capacity import measure
except ImportError:
    from positional_private_preflight import preflight
    from positional_recovery_batch import run
    from positional_recovery_plan import build as inventory
    from positional_calendar_integrity import compare
    from import_positional_archives import atomic_json
    from positional_storage_capacity import measure

def sync(repo,workspace,authorized=False,min_free_gib=5,calendar=None):
    if not authorized:raise ValueError("Private storage authorization required")
    p=preflight(repo,workspace,initialize=False,min_free_gib=min_free_gib)
    if p["status"]!="PRIVATE_WORKSPACE_READY":
        return dict(status=p["status"],network_requests=0,production_certified=False)
    capacity=measure(repo/"public/data",workspace,min_free_gib)
    if capacity["status"]!="SEED_CAPACITY_LOWER_BOUND_MET":
        return dict(status=capacity["status"],capacity=capacity,network_requests=0,production_certified=False)
    # Never resume an access-denied source in a scheduled operation.
    report=run(repo/"public/data",workspace,offline_only=True)
    data=dict(status=report["status"],observed_at=datetime.now(timezone.utc).isoformat(),
        recovery=report,capacity=capacity,network_requests=0,production_certified=False)
    if report["status"]=="OFFLINE_IMPORT_COMPLETE":
        root=workspace/"normalized"
        coverage=inventory(root)
        data["coverage"]={k:v for k,v in coverage.items() if k!="missing_sessions"}
        # Separate the exact missing calendar sessions from field gaps on
        # existing dates. Do not infer exchange sessions from weekdays.
        if calendar:
            index=json.loads((root/"nse-fo-history/index.json").read_text())
            data["calendar"]=compare(json.loads(calendar.read_text()),[x["marketDate"] for x in index["dates"]])
        else:data["calendar"]={"status":"NOT_INDEPENDENTLY_REVIEWED"}
        data["status"]="SYNC_COMPLETE_RESEARCH_GAPS" if coverage["missing_sessions"] or data["calendar"]["status"]!="CONTINUITY_MATCHED" else "SYNC_COMPLETE_REVIEWED_COVERAGE"
    atomic_json(workspace/"reports/daily-archive-sync.json",data)
    return data

def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",type=Path,default=Path("."));p.add_argument("--workspace",type=Path,required=True)
    p.add_argument("--authorize-storage",action="store_true");p.add_argument("--min-free-gib",type=int,default=5)
    p.add_argument("--calendar",type=Path)
    a=p.parse_args()
    r=sync(a.repo,a.workspace,a.authorize_storage,a.min_free_gib,a.calendar)
    print(json.dumps(r,indent=2,allow_nan=False))
    if not r["status"].startswith("SYNC_COMPLETE_"):raise SystemExit(1)
if __name__=="__main__":main()
