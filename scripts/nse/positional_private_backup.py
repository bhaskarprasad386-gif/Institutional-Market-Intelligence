"""Offline private backup and restored-copy verification.
Run only with all writers stopped. No remote upload, deletion, or overwrite.
A local verified copy is not an independent disaster-recovery backup.
"""
import argparse,fcntl,hashlib,json,os,shutil,stat
from pathlib import Path
from datetime import datetime,timezone
try:
    from .import_positional_archives import atomic_json
except ImportError:
    from import_positional_archives import atomic_json

DIRS=("raw","normalized","disclosures","candidate-observations","reports")
FILES=("source-access-block.json","recovery-checkpoint.json","offline-import-checkpoint.json")
MANIFEST="backup-manifest.json"

def private(path):
    for p in (path.absolute(),*path.absolute().parents):
        if p.is_symlink():raise ValueError("Symlink unsupported")
    if "public" in path.resolve().parts:raise ValueError("Private filesystem required")
    return path.resolve()

def secure_dir(path):
    if not path.is_dir() or path.stat().st_uid!=os.getuid() or stat.S_IMODE(path.stat().st_mode)&0o077:
        raise ValueError("Private owner-only directory required")

def digest(path):
    if path.is_symlink() or not path.is_file():raise ValueError("Only regular files supported")
    h=hashlib.sha256();size=0
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            h.update(chunk);size+=len(chunk)
    return dict(sha256=h.hexdigest(),bytes=size)

def inventory(root):
    rows={}
    for name in DIRS:
        folder=root/name
        if folder.is_symlink():raise ValueError("Symlink directory unsupported")
        if not folder.exists():continue
        if not folder.is_dir():raise ValueError("Invalid archive directory")
        for p in sorted(folder.rglob("*")):
            if p.is_symlink():raise ValueError("Symlink unsupported")
            if p.is_dir():continue
            rows[p.relative_to(root).as_posix()]=digest(p)
    for name in FILES:
        p=root/name
        if p.exists() or p.is_symlink():rows[name]=digest(p)
    return rows

def backup(source,destination,authorized=False):
    if not authorized:raise ValueError("Explicit private backup authorization required")
    source,destination=private(source),private(destination)
    secure_dir(source);secure_dir(destination.parent)
    if source==destination or source in destination.parents or destination in source.parents:
        raise ValueError("Separate nonnested directories required")
    if destination.exists():raise FileExistsError("Backup destination already exists")
    lock=source/".recovery.lock"
    if lock.is_symlink():raise ValueError("Invalid lock")
    with lock.open("a") as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        original=inventory(source)
        total=sum(v["bytes"] for v in original.values())
        if not original:raise ValueError("Empty workspace")
        if shutil.disk_usage(destination.parent).free<total+1024**3:raise ValueError("Insufficient backup free space")
        destination.mkdir(mode=0o700)
        for name in DIRS:(destination/name).mkdir(mode=0o700)
        for rel,meta in original.items():
            target=destination/rel
            target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            with (source/rel).open("rb") as inp,target.open("xb") as out:
                os.fchmod(out.fileno(),0o600)
                shutil.copyfileobj(inp,out);out.flush();os.fsync(out.fileno())
            if digest(target)!=meta:raise RuntimeError("Copy integrity mismatch")
        if inventory(source)!=original or inventory(destination)!=original:
            raise RuntimeError("Source changed during backup; incomplete copy has no manifest")
        record=dict(schema_version=1,created_at=datetime.now(timezone.utc).isoformat(),files=original)
        atomic_json(destination/MANIFEST,record)
    return verify(destination)

def verify(root):
    root=private(root);secure_dir(root)
    path=root/MANIFEST
    if path.is_symlink() or not path.is_file():return dict(status="MANIFEST_MISSING",production_certified=False)
    r=json.loads(path.read_text());actual=inventory(root)
    expected=r.get("files")
    if r.get("schema_version")!=1 or not isinstance(expected,dict) or not expected:raise ValueError("Invalid backup manifest")
    missing=set(expected)-set(actual);extra=set(actual)-set(expected)
    changed={k for k in set(expected)&set(actual) if expected[k]!=actual[k]}
    return dict(status="BACKUP_BYTES_VERIFIED" if not (missing or extra or changed) else "BACKUP_INTEGRITY_FAILED",
        files=len(actual),bytes=sum(v["bytes"] for v in actual.values()),missing_count=len(missing),
        extra_count=len(extra),changed_count=len(changed),production_certified=False,
        limitations="Byte comparison only, not signature authentication, independent backup, or successful application restore. All writers must be stopped.")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path);p.add_argument("--destination",type=Path,required=True)
    p.add_argument("--authorize-storage",action="store_true");p.add_argument("--verify-only",action="store_true")
    a=p.parse_args()
    if not a.verify_only and not a.source:p.error("Source required")
    r=verify(a.destination) if a.verify_only else backup(a.source,a.destination,a.authorize_storage)
    print(json.dumps(r,indent=2))
    if r["status"]!="BACKUP_BYTES_VERIFIED":raise SystemExit(1)
if __name__=="__main__":main()
