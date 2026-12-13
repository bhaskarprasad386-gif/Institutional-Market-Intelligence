"""Resumable private historical acquisition, with one writer and bounded batches.
No network action without explicit authorization. Raw data stays on the chosen
private filesystem; only aggregate coverage is written to checkpoint reports.
"""
import argparse,fcntl,json,os,tempfile,time
from pathlib import Path
from datetime import datetime,timezone
try:
    from .positional_archive_recovery import seed,recover
    from .positional_recovery_plan import build as inventory
    from .import_positional_archives import ingest,private_root
except ImportError:
    from positional_archive_recovery import seed,recover
    from positional_recovery_plan import build as inventory
    from import_positional_archives import ingest,private_root

KEYS=("cash_recovery_sessions","missing_options_file_sessions","missing_ohlc_stock_days")
def coverage(r):return {k:r[k] for k in KEYS}
def checkpoint(path,report):
    with tempfile.NamedTemporaryFile(dir=path.parent,mode="w",encoding="utf-8",delete=False) as f:
        tmp=Path(f.name)
        json.dump(report,f,allow_nan=False,indent=2);f.flush();os.fsync(f.fileno())
    try:os.replace(tmp,path)
    finally:tmp.unlink(missing_ok=True)

def run(base,workspace,authorized=False,max_batches=1,requests_per_batch=10,
        seed_fn=seed,inventory_fn=inventory,recover_fn=recover,ingest_fn=ingest,pause=time.sleep):
    if not authorized:raise ValueError("Explicit acquisition authorization required")
    if not isinstance(max_batches,int) or isinstance(max_batches,bool) or not 1<=max_batches<=5:
        raise ValueError("Batch count must be 1..5")
    if not isinstance(requests_per_batch,int) or isinstance(requests_per_batch,bool) or not 1<=requests_per_batch<=10:
        raise ValueError("Requests per batch must be 1..10")
    private_root(workspace)
    base,workspace=base.resolve(),workspace.resolve()
    if base==workspace or base in workspace.parents or workspace in base.parents:
        raise ValueError("Distinct nonnested workspace required")
    workspace.mkdir(parents=True,exist_ok=True,mode=0o700)
    raw=workspace/"raw";normalized=workspace/"normalized"
    for path in (raw,normalized,workspace/"recovery-checkpoint.json",workspace/".recovery.lock"):
        if path.is_symlink():raise ValueError("Workspace symlinks unsupported")
    with (workspace/".recovery.lock").open("a") as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise RuntimeError("Recovery already running")
        seed_fn(base,normalized)
        before=inventory_fn(normalized)
        report=dict(status="STARTED",before=coverage(before),after=coverage(before),
            batches=[],requests=0,raw_data_published=False)
        checkpoint(workspace/"recovery-checkpoint.json",report)
        for index in range(max_batches):
            if not before["missing_sessions"]:
                report["status"]="INVENTORY_COMPLETE";break
            if index:pause(10)
            result=recover_fn(before,raw,True,requests_per_batch)
            imported=ingest_fn(raw,normalized,supplement_ohlc=True)
            after=inventory_fn(normalized)
            a,b=coverage(before),coverage(after)
            rejected=sum(len(x["rejected"]) for x in imported.values())
            report["requests"]+=result["requests"]
            report["after"]=b
            report["batches"].append(dict(index=index+1,before=a,after=b,
                requests=result["requests"],source_status=result["status"],
                source_results=[{k:x[k] for k in ("date","kind","status","code","error") if k in x}
                                for x in result["results"]],import_rejections=rejected))
            if result["status"]=="SOURCE_ACCESS_BLOCKED":status="SOURCE_ACCESS_BLOCKED"
            elif rejected:status="IMPORT_REVIEW_REQUIRED"
            elif any(b[k]>a[k] for k in KEYS):status="COVERAGE_REGRESSION"
            elif not after["missing_sessions"]:status="INVENTORY_COMPLETE"
            elif not any(b[k]<a[k] for k in KEYS):status="NO_COVERAGE_PROGRESS"
            else:status="BATCH_LIMIT_REACHED"
            report["status"]=status
            report["updated_at"]=datetime.now(timezone.utc).isoformat()
            checkpoint(workspace/"recovery-checkpoint.json",report)
            if status!="BATCH_LIMIT_REACHED":break
            before=after
        checkpoint(workspace/"recovery-checkpoint.json",report)
        return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base",type=Path,required=True);p.add_argument("--workspace",type=Path,required=True)
    p.add_argument("--authorize-acquisition",action="store_true")
    p.add_argument("--max-batches",type=int,default=1);p.add_argument("--requests-per-batch",type=int,default=10)
    a=p.parse_args()
    result=run(a.base,a.workspace,a.authorize_acquisition,a.max_batches,a.requests_per_batch)
    print(json.dumps(result,allow_nan=False,indent=2))
    if result["status"] not in ("INVENTORY_COMPLETE","BATCH_LIMIT_REACHED"):raise SystemExit(1)
if __name__=="__main__":main()
