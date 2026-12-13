"""Explicit, offline, single-session options repair. No acquisition or public writes."""
import argparse,fcntl,hashlib,json,os,re,stat
from pathlib import Path
from datetime import date
try:
    from .import_positional_archives import archive_day,read_csv,parse_options,validated_option_rows,atomic_json,private_root
except ImportError:
    from import_positional_archives import archive_day,read_csv,parse_options,validated_option_rows,atomic_json,private_root

def digest(data):return hashlib.sha256(data).hexdigest()
def safe_path(path):
    for p in (path.absolute(),*path.absolute().parents):
        if p.is_symlink():raise ValueError("Symlink path unsupported")
    return path.resolve(strict=True)

def repair(workspace,raw,day,expected_old_sha256,expected_source_sha256,authorized=False):
    if not authorized:raise ValueError("Explicit repair authorization required")
    if date.fromisoformat(day).isoformat()!=day:raise ValueError("Canonical date required")
    if not all(isinstance(x,str) and re.fullmatch("[0-9a-f]{64}",x) for x in (expected_old_sha256,expected_source_sha256)):
        raise ValueError("Reviewed source and old file SHA-256 required")
    workspace=safe_path(workspace);private_root(workspace)
    if not workspace.is_dir() or workspace.stat().st_uid!=os.getuid() or stat.S_IMODE(workspace.stat().st_mode)&0o077:
        raise ValueError("Owner-only workspace required")
    raw=safe_path(raw)
    if raw.parent!=workspace/"raw/fo" or not raw.is_file() or archive_day(raw,"fo")!=day:
        raise ValueError("Expected local same-day raw FO report")
    dest=safe_path(workspace/"normalized/nse-options-history"/(day+".json"))
    if not dest.is_file():raise ValueError("Existing options session required")
    lock=workspace/".recovery.lock"
    if lock.is_symlink():raise ValueError("Invalid lock")
    with lock.open("a") as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        old=dest.read_bytes()
        if digest(old)!=expected_old_sha256:raise ValueError("Existing archive hash changed")
        payload,source_hash=read_csv(raw)
        if source_hash!=expected_source_sha256:raise ValueError("Raw source hash mismatch")
        rows=parse_options(payload,day,stock_only=True)
        record=dict(source="Reviewed offline options repair",fileName=raw.name,
            sourceSha256=source_hash,marketDate=day,rowCount=len(rows),rows=rows,
            replacedSha256=expected_old_sha256)
        incoming=validated_option_rows(record,day)
        try:original=validated_option_rows(json.loads(old),day)
        except (ValueError,TypeError,AttributeError,KeyError):original=None
        if original==incoming:
            return dict(status="NO_REPAIR_REQUIRED",market_date=day,requests=0,production_certified=False)
        # Preserve prior bytes in the reports tree included in private backups.
        folder=workspace/"reports/options-repair-originals"
        if folder.is_symlink() or folder.parent.is_symlink():raise ValueError("Invalid repair backup path")
        folder.mkdir(mode=0o700,exist_ok=True)
        backup=folder/(day+"-"+expected_old_sha256+".bin")
        if backup.is_symlink():raise ValueError("Invalid repair backup")
        if not backup.exists():
            with backup.open("xb") as h:
                os.fchmod(h.fileno(),0o600);h.write(old);h.flush();os.fsync(h.fileno())
            fd=os.open(folder,os.O_RDONLY|os.O_DIRECTORY)
            try:os.fsync(fd)
            finally:os.close(fd)
        if digest(backup.read_bytes())!=expected_old_sha256:raise ValueError("Preserved original hash mismatch")
        atomic_json(dest,record)
        return dict(status="REPAIRED_RESEARCH_ONLY",market_date=day,rows=len(rows),
            old_sha256=expected_old_sha256,source_sha256=source_hash,new_sha256=digest(dest.read_bytes()),
            requests=0,production_certified=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workspace",type=Path,required=True)
    p.add_argument("--raw",type=Path,required=True)
    p.add_argument("--day",required=True)
    p.add_argument("--expected-old-sha256",required=True)
    p.add_argument("--expected-source-sha256",required=True)
    p.add_argument("--authorize-repair",action="store_true")
    a=p.parse_args()
    os.umask(0o077)
    print(json.dumps(repair(a.workspace,a.raw,a.day,a.expected_old_sha256,a.expected_source_sha256,a.authorize_repair),indent=2))
if __name__=="__main__":main()
