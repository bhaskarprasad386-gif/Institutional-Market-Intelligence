"""Bounded private archive recovery from known NSE EOD endpoints.
Explicit acquisition authorization required; no access-control bypass,
no deployment, no public publishing, no inferred historical membership.
Legacy derivatives require separately obtained offline files.
"""
import argparse
import hashlib
import json
import shutil
import tempfile
import time
import zipfile
import urllib.request
from urllib.error import HTTPError
from datetime import date
from pathlib import Path
try:
    from .import_positional_archives import (private_root,read_csv,parse_cash,parse_futures,
        parse_options,ingest,atomic_json,supplement_cash,MAX_ARCHIVE_BYTES,MAX_CSV_BYTES)
    from .positional_recovery_plan import build as inventory
except ImportError:
    from import_positional_archives import (private_root,read_csv,parse_cash,parse_futures,
        parse_options,ingest,atomic_json,supplement_cash,MAX_ARCHIVE_BYTES,MAX_CSV_BYTES)
    from positional_recovery_plan import build as inventory

CASH="https://nsearchives.nseindia.com/products/content/"
FO="https://nsearchives.nseindia.com/content/fo/"
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        raise ValueError("Unexpected source redirect")
def fetch(url,limit):
    req=urllib.request.Request(url,headers={"User-Agent":"PositionalResearch/1.0",
        "Accept":"application/octet-stream,text/csv,application/zip"})
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=45) as response:
        payload=response.read(limit+1)
    if not payload or len(payload)>limit:raise ValueError("Invalid response size")
    return payload

def source_spec(day,kind):
    d=date.fromisoformat(day)
    if d.isoformat()!=day:raise ValueError("Noncanonical date")
    if kind=="cash":return CASH+"sec_bhavdata_full_"+d.strftime("%d%m%Y")+".csv",".csv",MAX_CSV_BYTES
    if kind=="fo":return FO+"BhavCopy_NSE_FO_0_0_0_"+d.strftime("%Y%m%d")+"_F_0000.csv.zip",".zip",MAX_ARCHIVE_BYTES
    raise ValueError("Unknown source kind")

def verify(path,day,kind):
    payload,digest=read_csv(path)
    if kind=="cash":
        rows=parse_cash(payload,day)
        if not any(all(r.get(k) is not None for k in ("openPrice","highPrice","lowPrice")) for r in rows):
            raise ValueError("No complete OHLC")
        return digest,len(rows)
    parse_futures(payload,day)
    return digest,len(parse_options(payload,day,stock_only=True))

def seed(base,target):
    private_root(target)
    if base.resolve()==target.resolve() or base.resolve() in target.resolve().parents or target.resolve() in base.resolve().parents:
        raise ValueError("Distinct nonnested research directories required")
    for name in ("nse-fo-history","nse-cash-delivery"):
        source=base/name;dest=target/name
        if not source.is_dir():raise ValueError("Missing seed archive")
        if source.is_symlink() or dest.is_symlink():raise ValueError("Archive directory symlink unsupported")
        dest.mkdir(parents=True,exist_ok=True)
        # Copy dated files only; indexes are derived from the merged inventory.
        for path in sorted(source.glob("*.json")):
            if path.is_symlink():raise ValueError("Symlink seed unsupported")
            if path.name=="index.json":continue
            try:
                if date.fromisoformat(path.stem).isoformat()!=path.stem:continue
            except ValueError:continue
            output=dest/path.name
            if output.is_symlink():raise ValueError("Symlink destination unsupported")
            if name=="nse-cash-delivery" and output.exists():
                # Future daily collectors may contain OHLC absent in our older
                # private copy. Supplement only exact same-date/symbol/close.
                raw=path.read_bytes()
                incoming=json.loads(raw)
                existing=json.loads(output.read_text())
                filled,conflicts=supplement_cash(existing,incoming,hashlib.sha256(raw).hexdigest())
                if conflicts:raise ValueError("Baseline cash supplement conflicts: "+path.name)
                if filled:atomic_json(output,existing)
            if not output.exists():
                obj=json.loads(path.read_text())
                if obj.get("marketDate")!=path.stem or not isinstance(obj.get("rows"),list) or not obj["rows"]:
                    raise ValueError("Invalid seed session: "+path.name)
            if not output.exists():
                with tempfile.NamedTemporaryFile(dir=dest,delete=False) as h:
                    temp=Path(h.name)
                try:
                    shutil.copyfile(path,temp)
                    import os
                    try:os.link(temp,output)
                    except FileExistsError:pass
                finally:temp.unlink(missing_ok=True)
        dates=[]
        for p in dest.glob("????-??-??.json"):
            if p.is_symlink() or not p.is_file() or date.fromisoformat(p.stem).isoformat()!=p.stem:
                raise ValueError("Invalid private session path")
            dates.append(p.stem)
        atomic_json(dest/"index.json",dict(count=len(dates),dates=[
            dict(marketDate=d,path=d+".json") for d in sorted(dates,reverse=True)]))

def recover(plan,source,authorized=False,max_requests=4,fetcher=fetch,pause=time.sleep):
    private_root(source)
    if not authorized:raise ValueError("Explicit acquisition authorization required")
    if not isinstance(max_requests,int) or isinstance(max_requests,bool) or not 1<=max_requests<=10:
        raise ValueError("Request budget must be 1..10")
    jobs=[]
    for row in plan["missing_sessions"]:
        day=row["market_date"]
        for kind,flag in (("cash","cash_required"),("fo","options_file_required")):
            if row.get(flag):jobs.append((day,kind))
    jobs=sorted(set(jobs),key=lambda j:(j[0],j[1]=="cash"),reverse=True)
    results=[];requests=0;blocked=False
    legacy=[(d,k) for d,k in jobs if k=="fo" and d<"2024-07-08"]
    jobs=[(d,k) for d,k in jobs if (d,k) not in legacy]
    for d,k in legacy:results.append(dict(date=d,kind=k,status="LEGACY_OFFLINE_REQUIRED"))
    for day,kind in jobs:
        url,suffix,limit=source_spec(day,kind)
        folder=source/kind;folder.mkdir(parents=True,exist_ok=True)
        target=folder/(day+suffix)
        if target.exists():
            try:
                digest,n=verify(target,day,kind)
                results.append(dict(date=day,kind=kind,status="VALID_EXISTING",sha256=digest,rows=n))
            except (ValueError,OSError,KeyError,RuntimeError,zipfile.BadZipFile) as e:
                results.append(dict(date=day,kind=kind,status="EXISTING_INVALID",error=type(e).__name__))
            continue
        if requests>=max_requests:break
        if requests:pause(2)
        requests+=1
        temp=None
        try:
            raw=fetcher(url,limit)
            if len(raw)>limit:raise ValueError("Response too large")
            with tempfile.NamedTemporaryFile(dir=folder,suffix=suffix,delete=False) as h:
                temp=Path(h.name);h.write(raw)
            digest,n=verify(temp,day,kind)
            # No overwrite; keep the verified source bytes.
            import os
            os.link(temp,target)
            results.append(dict(date=day,kind=kind,status="DOWNLOADED_VALIDATED",sha256=digest,rows=n,url=url))
        except HTTPError as e:
            results.append(dict(date=day,kind=kind,status="HTTP_ERROR",code=e.code))
            if e.code in (401,403,429):
                blocked=True
                break
        except Exception as e:
            results.append(dict(date=day,kind=kind,status="FAILED_VALIDATION_OR_FETCH",error=type(e).__name__))
        finally:
            if temp is not None:temp.unlink(missing_ok=True)
    return dict(status="SOURCE_ACCESS_BLOCKED" if blocked else "BOUNDED_BATCH_COMPLETE",
        requests=requests,total_planned=len(jobs)+len(legacy),legacy_offline_required=len(legacy),results=results,
        limitations="Known UDiFF endpoint only; legacy sources offline. No access-control retries or public data publication.")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base",type=Path,required=True)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--max-requests",type=int,default=4)
    p.add_argument("--authorize-acquisition",action="store_true")
    a=p.parse_args()
    if not a.authorize_acquisition:p.error("Acquisition authorization required")
    private_root(a.root);private_root(a.source)
    if a.source.resolve()==a.root.resolve() or a.root.resolve() in a.source.resolve().parents or a.source.resolve() in a.root.resolve().parents:
        p.error("Separate raw and normalized research directories required")
    seed(a.base,a.root)
    before=inventory(a.root)
    result=recover(before,a.source,True,a.max_requests)
    imported=ingest(a.source,a.root,supplement_ohlc=True)
    after=inventory(a.root)
    keys=("cash_recovery_sessions","missing_options_file_sessions","missing_ohlc_stock_days")
    report=dict(acquisition=result,imported=imported,before={k:before[k] for k in keys},after={k:after[k] for k in keys})
    print(json.dumps(report,allow_nan=False,indent=2))
    if result["status"]=="SOURCE_ACCESS_BLOCKED" or any(v["rejected"] for v in imported.values()):
        raise SystemExit(1)
if __name__=="__main__":main()
