"""Dedicated host offline scheduler entry point. No git fetch or network acquisition."""
import argparse,json,os,subprocess,stat
from pathlib import Path
try:
    from .positional_daily_private_sync import sync
except ImportError:
    from positional_daily_private_sync import sync

EXPECTED_ORIGINS=frozenset((
    "https://github.com/bhaskarprasad386-gif/Institutional-Market-Intelligence",
    "https://github.com/bhaskarprasad386-gif/Institutional-Market-Intelligence.git",
    "git@github.com:bhaskarprasad386-gif/Institutional-Market-Intelligence.git",
    "ssh://git@github.com/bhaskarprasad386-gif/Institutional-Market-Intelligence.git",
))
def check_checkout(repo):
    repo=repo.resolve(strict=True)
    def git(*args):
        return subprocess.check_output(["git","-C",str(repo),*args],text=True,timeout=10).strip()
    if Path(git("rev-parse","--show-toplevel")).resolve()!=repo:
        raise ValueError("Expected dedicated repository root")
    if git("config","--get","remote.origin.url") not in EXPECTED_ORIGINS:
        raise ValueError("Unexpected project origin; refusing scheduled operation")
    if git("status","--porcelain","--untracked-files=no"):
        raise ValueError("Tracked checkout changes require operator review")
    return git("rev-parse","HEAD")

def run(repo,workspace,authorized=False,min_free_gib=5,calendar=None):
    if not authorized:raise ValueError("Explicit independent storage authorization required")
    if os.geteuid()==0:raise ValueError("Use dedicated non-root research account")
    commit=check_checkout(repo)
    result=sync(repo,workspace,authorized=True,min_free_gib=min_free_gib,calendar=calendar)
    return dict(project="Institutional-Market-Intelligence",checkout_commit=commit,
                archive_sync=result,production_certified=False)

def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",type=Path,required=True);p.add_argument("--workspace",type=Path,required=True)
    p.add_argument("--authorize-storage",action="store_true");p.add_argument("--min-free-gib",type=int,default=5)
    p.add_argument("--calendar",type=Path)
    a=p.parse_args()
    r=run(a.repo,a.workspace,a.authorize_storage,a.min_free_gib,a.calendar)
    print(json.dumps(r,indent=2,allow_nan=False))
    if not r["archive_sync"]["status"].startswith("SYNC_COMPLETE_"):raise SystemExit(1)
if __name__=="__main__":main()
