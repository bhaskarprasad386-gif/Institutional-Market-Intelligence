"""Explicit private workspace preflight. No network, deployment or source acquisition."""
import argparse,json,os,shutil,stat,tempfile
from pathlib import Path

def preflight(repo,workspace,initialize=False,min_free_gib=5):
    if not isinstance(min_free_gib,int) or isinstance(min_free_gib,bool) or min_free_gib<1:
        raise ValueError("Positive integer storage reserve required")
    repo=repo.resolve(strict=True)
    if not (repo/".git").exists() or not (repo/"scripts/nse").is_dir():
        raise ValueError("Expected repository checkout")
    # Reject symlinks in existing workspace components before resolving.
    workspace=workspace.absolute()
    for p in (workspace,*workspace.parents):
        if p.is_symlink():raise ValueError("Workspace symlink unsupported")
    workspace=workspace.resolve()
    if workspace==repo or repo in workspace.parents or workspace in repo.parents or "public" in workspace.parts:
        raise ValueError("Private workspace must be outside repository and public trees")
    if not workspace.exists():
        if not initialize:return dict(status="WORKSPACE_NOT_INITIALIZED",network_requests=0)
        workspace.mkdir(mode=0o700,parents=True)
    if not workspace.is_dir():raise ValueError("Expected workspace directory")
    if workspace.stat().st_uid!=os.getuid() or stat.S_IMODE(workspace.stat().st_mode)&0o077:
        raise ValueError("Workspace must be owned by current user and inaccessible to group/other")
    free=shutil.disk_usage(workspace).free
    if free<min_free_gib*1024**3:
        return dict(status="INSUFFICIENT_FREE_SPACE",free_bytes=free,minimum_free_gib=min_free_gib,network_requests=0)
    dirs=("raw","normalized","disclosures","candidate-observations","reports")
    for name in dirs:
        p=workspace/name
        if p.is_symlink():raise ValueError("Workspace child symlink unsupported")
        if initialize:p.mkdir(mode=0o700,exist_ok=True)
        if not p.exists():return dict(status="WORKSPACE_INCOMPLETE",missing=name,network_requests=0)
        if not p.is_dir() or p.stat().st_uid!=os.getuid() or stat.S_IMODE(p.stat().st_mode)&0o077:
            raise ValueError("Private child directory permissions required")
    # Check the same atomic publication primitive used by the recovery ledger.
    with tempfile.TemporaryDirectory(dir=workspace) as d:
        a=Path(d)/"probe";b=Path(d)/"linked"
        with a.open("xb") as f:f.write(b"preflight");f.flush();os.fsync(f.fileno())
        os.link(a,b)
        if b.read_bytes()!=b"preflight":raise RuntimeError("Atomic link verification failed")
    return dict(status="PRIVATE_WORKSPACE_READY",free_bytes=free,minimum_free_gib=min_free_gib,
        source_access_blocked=(workspace/"source-access-block.json").exists(),
        normalized_archive_present=(workspace/"normalized/nse-fo-history/index.json").is_file(),
        network_requests=0,production_certified=False,
        limitations="Filesystem readiness only. No data recovered, backup verified or service scheduled.")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",type=Path,default=Path("."));p.add_argument("--workspace",type=Path,required=True)
    p.add_argument("--initialize",action="store_true");p.add_argument("--min-free-gib",type=int,default=5)
    a=p.parse_args();r=preflight(a.repo,a.workspace,a.initialize,a.min_free_gib)
    print(json.dumps(r,indent=2))
    if r["status"]!="PRIVATE_WORKSPACE_READY":raise SystemExit(1)
if __name__=="__main__":main()
