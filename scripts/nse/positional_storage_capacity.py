"""Measure existing archive footprint without downloading data or estimating absent files."""
import argparse,json,shutil,stat
from pathlib import Path
from datetime import date
try:
    from .import_positional_archives import atomic_json,private_root
except ImportError:
    from import_positional_archives import atomic_json,private_root

FOLDERS=("nse-fo-history","nse-cash-delivery","nse-options-history","nse-sector-history")

def session_files(folder):
    if folder.is_symlink():raise ValueError("Archive folder symlink unsupported")
    if not folder.exists():return {}
    if not folder.is_dir():raise ValueError("Archive folder required")
    out={}
    for p in folder.glob("????-??-??.json"):
        if p.is_symlink() or not stat.S_ISREG(p.stat().st_mode):raise ValueError("Invalid archive file")
        if date.fromisoformat(p.stem).isoformat()!=p.stem:raise ValueError("Invalid session name")
        out[p.stem]=p.stat().st_size
    return out

def summarize(rows):
    return dict(sessions=len(rows),logical_bytes=sum(rows.values()),
        maximum_session_bytes=max(rows.values(),default=0),
        mean_session_bytes=round(sum(rows.values())/len(rows)) if rows else None)

def measure(base,workspace=None,reserve_gib=5):
    if type(reserve_gib) is not int or reserve_gib<1:raise ValueError("Positive integer reserve required")
    base=base.resolve(strict=True)
    if not base.is_dir():raise ValueError("Baseline directory required")
    if workspace is not None:
        private_root(workspace)
        if workspace.is_symlink():raise ValueError("Workspace symlink unsupported")
        workspace=workspace.resolve(strict=True)
        if not workspace.is_dir() or workspace==base or base in workspace.parents or workspace in base.parents:
            raise ValueError("Separate existing workspace required")
        if (workspace/"normalized").is_symlink():raise ValueError("Normalized root symlink unsupported")
    result={};missing=0
    for folder in FOLDERS:
        source=session_files(base/folder)
        dest=session_files(workspace/"normalized"/folder) if workspace else {}
        # Current seed intentionally copies only futures and cash history.
        pending=sum(size for d,size in source.items() if d not in dest) if folder in FOLDERS[:2] else 0
        missing+=pending
        result[folder]=dict(baseline=summarize(source),private=summarize(dest),pending_seed_bytes=pending)
    reserve=reserve_gib*1024**3
    output=dict(status="BASELINE_STORAGE_MEASURED",archives=result,baseline_logical_bytes=sum(r["baseline"]["logical_bytes"] for r in result.values()),
        pending_seed_bytes=missing,reserve_bytes=reserve,minimum_free_before_seed_bytes=missing+reserve,
        workspace_checked=workspace is not None,network_requests=0,production_certified=False,
        limitations="Logical dated JSON file sizes only. Excludes missing raw/options/sector files, indexes, git checkout, backups, filesystem overhead and parser memory. Minimum is a lower bound, not full historical storage requirement.")
    if workspace:
        free=shutil.disk_usage(workspace).free
        output.update(free_bytes=free,status="SEED_CAPACITY_LOWER_BOUND_MET" if free>=missing+reserve else "INSUFFICIENT_SEED_CAPACITY")
    return output

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base",type=Path,default=Path("public/data"))
    p.add_argument("--workspace",type=Path);p.add_argument("--reserve-gib",type=int,default=5)
    p.add_argument("--output",type=Path)
    a=p.parse_args();r=measure(a.base,a.workspace,a.reserve_gib)
    if a.output:
        private_root(a.output)
        atomic_json(a.output,r)
    print(json.dumps(r,indent=2,allow_nan=False))
    if r["status"]=="INSUFFICIENT_SEED_CAPACITY":raise SystemExit(1)
if __name__=="__main__":main()
