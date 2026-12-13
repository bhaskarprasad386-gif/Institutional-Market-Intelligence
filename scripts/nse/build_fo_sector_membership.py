"""Free current classification discovery, restricted to actual stock futures.
Never backdate a constituent list. Observation time is not effective date.
"""
import argparse,csv,hashlib,io,json
from datetime import datetime,timezone,timedelta
from pathlib import Path
from urllib.request import Request,urlopen
URLS=("https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv",
      "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv")
IST=timezone(timedelta(hours=5,minutes=30))

def parse(raw):
    lines=raw.decode("utf-8-sig").splitlines()
    i=next((i for i,l in enumerate(lines) if "company name" in l.lower() and "symbol" in l.lower()),None)
    if i is None: raise ValueError("CSV header missing")
    out={}
    for row in csv.DictReader(io.StringIO("\n".join(lines[i:]))):
        r={str(k or "").strip().lower():str(v or "").strip() for k,v in row.items()}
        s=r.get("symbol","").upper()
        if r.get("series","EQ").upper()!="EQ":continue
        if not s or not r.get("industry") or not r.get("company name") or s in out:
            raise ValueError("Missing or duplicate classification")
        out[s]=dict(symbol=s,name=r["company name"],sector=r["industry"])
    if not 480<=len(out)<=520:raise ValueError("Incomplete constituent list")
    return out

def download(url):
    req=Request(url,headers={"User-Agent":"InstitutionalMarketResearch/1.0","Accept":"text/csv","Referer":"https://www.niftyindices.com/"})
    with urlopen(req,timeout=20) as r:
        raw=r.read(1_000_001)
    if len(raw)>1_000_000:raise ValueError("Oversized CSV")
    return raw

def atomic(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj,allow_nan=False,separators=(",",":")),encoding="utf-8")
    tmp.replace(path)

def build(root,now,fetcher=download):
    fo=json.loads((root/"nse-fo-latest.json").read_text())
    symbols={r["symbol"] for r in fo["rows"] if r.get("instrumentType") in ("STF","FUTSTK") and r.get("tradeDate")==fo["marketDate"]}
    errors=[]
    for url in URLS:
        try:
            raw=fetcher(url)
            mapping=parse(raw)
            covered=sorted(symbols&mapping.keys())
            return dict(status="FETCHED",observed_at=now,market_date=fo["marketDate"],source_url=url,
                        source_sha256=hashlib.sha256(raw).hexdigest(),universe_count=len(symbols),
                        mapped_count=len(covered),unmapped=sorted(symbols-mapping.keys()),
                        stocks=[mapping[s] for s in covered],
                        limitations="Current public constituent industry labels, not historical effective membership; only matched F&O stocks.")
        except Exception as exc:
            errors.append(type(exc).__name__)
    return dict(status="UNAVAILABLE",observed_at=now,market_date=fo["marketDate"],
                universe_count=len(symbols),mapped_count=0,unmapped=sorted(symbols),stocks=[],errors=errors)

def persist(root,result):
    atomic(root/"fo-sector-membership-latest.json",result)
    if result["status"]=="FETCHED":
        # Archive by observation date, not the older bhavcopy date. Preserve first successful observation.
        day=datetime.fromisoformat(result["observed_at"]).astimezone(IST).date().isoformat()
        path=root/"fo-sector-observations"/(day+".json")
        if not path.exists():atomic(path,result)

def observed_memberships(root,days):
    """Latest previously observed classification as of signal-day 15:30 IST.
    This is an observed proxy, not a verified historical effective-date list.
    Never use an evening observation for that same day's close signal.
    """
    observations=[]
    for path in sorted((root/"fo-sector-observations").glob("????-??-??.json")):
        try:
            p=json.loads(path.read_text())
            t=datetime.fromisoformat(p["observed_at"])
            if t.tzinfo is None or p["status"]!="FETCHED" or t.astimezone(IST).date().isoformat()!=path.stem:
                continue
            mapping={x["symbol"]:x["sector"] for x in p["stocks"] if x.get("symbol") and x.get("sector")}
            if len(mapping)!=len(p["stocks"]) or len(mapping)!=p["mapped_count"] or len(mapping)<50:
                continue
            observations.append((t,mapping))
        except (ValueError,KeyError,TypeError,OSError,AttributeError):
            continue
    observations.sort(key=lambda x:x[0])
    result={}
    i=0
    latest=None
    for day in sorted(days):
        cutoff=datetime.fromisoformat(day+"T15:30:00").replace(tzinfo=IST)
        while i<len(observations) and observations[i][0]<=cutoff:
            latest=observations[i]
            i+=1
        if latest and cutoff-latest[0]<=timedelta(days=7):
            result[day]=latest[1]
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=Path("public/data"))
    a=p.parse_args()
    x=build(a.root,datetime.now(timezone.utc).isoformat())
    persist(a.root,x)
    print(json.dumps({k:v for k,v in x.items() if k not in ("stocks","unmapped")}))
