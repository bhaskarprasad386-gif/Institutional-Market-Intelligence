"""Audit archive dates against an explicitly reviewed exchange session list.
No weekday inference: special sessions, holidays and exceptional closures
must be supplied by the reviewer. No network or automatic acquisition.
"""
import argparse,hashlib,json,re
from datetime import date,datetime,timezone,timedelta
from pathlib import Path
from urllib.parse import urlparse
try:
    from .import_positional_archives import atomic_json,private_root
except ImportError:
    from import_positional_archives import atomic_json,private_root
IST=timezone(timedelta(hours=5,minutes=30))
HOSTS={"nseindia.com","www.nseindia.com","nsearchives.nseindia.com","nsearchives.nseindia.in"}
def day(v):
    if not isinstance(v,str) or date.fromisoformat(v).isoformat()!=v:raise ValueError("Canonical session date required")
    return v
def validate(record):
    if record.get("verified") is not True or record.get("complete_session_scope") is not True or record.get("segment")!="NSE_EQUITY_FO":
        raise ValueError("Reviewed complete session list required")
    start,end=day(record["from"]),day(record["to"])
    if start>end:raise ValueError("Invalid calendar interval")
    u=urlparse(record["source_url"])
    if u.scheme!="https" or u.hostname not in HOSTS or u.username or u.password:raise ValueError("Official source required")
    if not re.fullmatch("[a-f0-9]{64}",record["source_sha256"]):raise ValueError("Source digest required")
    t=datetime.fromisoformat(record["reviewed_at"].replace("Z","+00:00"))
    if t.tzinfo is None or t>datetime.now(timezone.utc) or end>t.astimezone(IST).date().isoformat():
        raise ValueError("Only reviewed elapsed session range")
    days=[day(d) for d in record["sessions"]]
    if not days or days!=sorted(set(days)) or days[0]<start or days[-1]>end:raise ValueError("Invalid reviewed session list")
    return start,end,days

def compare(record,archived):
    start,end,sessions=validate(record)
    actual=[day(d) for d in archived]
    if len(actual)!=len(set(actual)):raise ValueError("Duplicate archive session")
    inside={d for d in actual if start<=d<=end}
    expected=set(sessions)
    missing=sorted(expected-inside);unexpected=sorted(inside-expected)
    return dict(status="CONTINUITY_MATCHED" if not missing and not unexpected else "CONTINUITY_GAPS",
        from_date=start,to_date=end,expected_sessions=len(expected),matched_sessions=len(expected&inside),
        missing_sessions=missing,unexpected_sessions=unexpected,outside_reviewed_range=len(actual)-len(inside),
        source_sha256=record["source_sha256"],production_certified=False,
        limitations="Comparison against operator-reviewed session list. The importer does not independently verify official calendar content or market-data completeness.")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True);p.add_argument("--calendar",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();private_root(a.output)
    idx=json.loads((a.root/"nse-fo-history/index.json").read_text())
    r=compare(json.loads(a.calendar.read_text()),[x["marketDate"] for x in idx["dates"]])
    a.output.parent.mkdir(parents=True,exist_ok=True)
    atomic_json(a.output,r);print(json.dumps(r,indent=2))
    if r["status"]!="CONTINUITY_MATCHED":raise SystemExit(1)
if __name__=="__main__":main()
