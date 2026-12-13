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

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=Path("public/data"))
    a=p.parse_args()
    x=build(a.root,datetime.now(timezone.utc).isoformat())
    persist(a.root,x)
    print(json.dumps({k:v for k,v in x.items() if k not in ("stocks","unmapped")}))
