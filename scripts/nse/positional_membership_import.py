"""Import reviewed historical stock classifications, never current-list backfill.

Input is one dated CSV plus a manifest attesting the source scope and known-at
time. Effective-date and availability assertions require independent review.
Output stays in a private research directory; no automatic network requests.
"""
import argparse,csv,hashlib,io,json,os,re,tempfile
from datetime import date,datetime,time,timezone,timedelta
from pathlib import Path
from urllib.parse import urlparse
try:
    from .import_positional_archives import private_root
except ImportError:
    from import_positional_archives import private_root

IST=timezone(timedelta(hours=5,minutes=30))
HOSTS={"nseindia.com","www.nseindia.com","nsearchives.nseindia.com","nsearchives.nseindia.in","niftyindices.com","www.niftyindices.com"}
def timestamp(raw):
    t=datetime.fromisoformat(raw.replace("Z","+00:00"))
    if t.tzinfo is None:raise ValueError("Explicit timezone required")
    return t

def convert(raw,manifest,days):
    if len(raw)>8*1024*1024:raise ValueError("Input too large")
    if manifest.get("verified") is not True or manifest.get("rights")!="PUBLIC_FACTS" or manifest.get("complete_classification_scope") is not True:
        raise ValueError("Reviewed classification and acquisition rights required")
    day=date.fromisoformat(manifest["market_date"])
    if day.isoformat() not in days:raise ValueError("Not an archived trading session")
    if manifest.get("effective_date")!=day.isoformat():raise ValueError("Exact effective date required")
    published=timestamp(manifest["published_at"])
    known=timestamp(manifest["historically_available_at"])
    reviewed=timestamp(manifest["reviewed_at"])
    if not published<=known<=datetime.combine(day,time(15,30),IST) or reviewed<known:
        raise ValueError("Classification not known by signal close")
    if reviewed>datetime.now(timezone.utc):raise ValueError("Future review")
    if manifest.get("availability_basis")!="REVIEWED_DATED_SOURCE":raise ValueError("Historical availability evidence required")
    u=urlparse(manifest["source_url"])
    if u.scheme!="https" or u.hostname not in HOSTS or u.username or u.password:raise ValueError("Source identity")
    digest=hashlib.sha256(raw).hexdigest()
    if digest!=manifest.get("source_sha256"):raise ValueError("Digest mismatch")
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if not reader.fieldnames or len(reader.fieldnames)!=2 or set(reader.fieldnames)!={"symbol","sector"}:
        raise ValueError("Unexpected classification schema")
    membership={}
    for r in reader:
        if None in r or any(v is None for v in r.values()):raise ValueError("Malformed row")
        symbol=r["symbol"].strip();sector=r["sector"].strip()
        if not re.fullmatch(r"[A-Z0-9&_-]{1,40}",symbol) or not sector or len(sector)>120 or symbol in membership:
            raise ValueError("Invalid or duplicate stock identity")
        membership[symbol]=sector
    if not membership:raise ValueError("Empty classification")
    return dict(marketDate=day.isoformat(),asOf=day.isoformat(),membership=membership,
        sourceUrl=manifest["source_url"],sourceSha256=digest,availableAt=manifest["historically_available_at"],
        reviewedAt=manifest["reviewed_at"],classificationBasis="REVIEWED_DATED_SOURCE",
        limitations="Upstream historical availability review is not independently established by importer. Exact session only; no backfill.")

def store(root,record):
    private_root(root)
    folder=root/"nse-sector-history";folder.mkdir(parents=True,exist_ok=True)
    path=folder/(date.fromisoformat(record["marketDate"]).isoformat()+".json")
    if path.exists():
        if json.loads(path.read_text())==record:return "EXISTING_IDENTICAL"
        raise ValueError("Conflicting historical classification already exists")
    with tempfile.NamedTemporaryFile(dir=folder,mode="w",delete=False,encoding="utf-8") as f:
        tmp=Path(f.name);json.dump(record,f,allow_nan=False,sort_keys=True);f.flush();os.fsync(f.fileno())
    try:os.link(tmp,path)
    finally:tmp.unlink(missing_ok=True)
    return "STORED"

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("csv","manifest","root"):p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    private_root(a.root)
    index=json.loads((a.root/"nse-fo-history/index.json").read_text())
    if a.csv.stat().st_size>8*1024*1024:p.error("Input too large")
    r=convert(a.csv.read_bytes(),json.loads(a.manifest.read_text()),{x["marketDate"] for x in index["dates"]})
    print(json.dumps(dict(status=store(a.root,r),market_date=r["marketDate"],mapped_stocks=len(r["membership"]))))
if __name__=="__main__":main()
