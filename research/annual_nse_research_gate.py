"""Cross-year reconciliation quality gate for positional research.

Does not approve raw NSE prices for adjusted RSI calculations. Reports
coverage, collisions, date continuity and source provenance.
"""
import argparse
import csv
import hashlib
import json
from collections import Counter,defaultdict
from datetime import date
from pathlib import Path

def _hash(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for chunk in iter(lambda:f.read(1<<20),b""):h.update(chunk)
    return h.hexdigest()

def evaluate_verified_exports(paths,*,min_sessions=75,require_adjusted=True):
    if min_sessions<2:raise ValueError("min_sessions must be >=2")
    counts=Counter();by_symbol=defaultdict(list);seen=set();sources=set()
    collisions=[];invalid=[];files=[]
    for path in paths:
        path=Path(path)
        files.append({"path":str(path),"sha256":_hash(path)})
        with path.open(newline="",encoding="utf-8-sig") as f:
            reader=csv.DictReader(f)
            required={"symbol","date","open","high","low","close","source_id","raw_unadjusted"}
            if not required.issubset(reader.fieldnames or []):
                raise ValueError("Missing required verified export columns")
            for line,row in enumerate(reader,2):
                counts["rows"]+=1
                symbol=row["symbol"].strip();day=row["date"].strip()
                try:
                    date.fromisoformat(day)
                    prices=[float(row[k]) for k in ("open","high","low","close")]
                    if not symbol or not row["source_id"].strip() or min(prices)<=0 or not(
                        prices[2]<=prices[0]<=prices[1] and prices[2]<=prices[3]<=prices[1]):
                        raise ValueError("Invalid provenance/OHLC")
                    raw=row["raw_unadjusted"].strip().lower()
                    if raw not in ("true","false"):raise ValueError("Invalid raw flag")
                except (ValueError,TypeError) as e:
                    invalid.append({"file":str(path),"line":line,"error":str(e)})
                    continue
                key=(symbol,day)
                if key in seen:
                    collisions.append({"symbol":symbol,"date":day})
                    continue
                seen.add(key);sources.add(row["source_id"].strip())
                by_symbol[symbol].append((day,raw=="true"))
    eligible=[];blocked=[]
    for symbol,rows in sorted(by_symbol.items()):
        rows.sort()
        reasons=[]
        if len(rows)<min_sessions:reasons.append("INSUFFICIENT_SESSIONS")
        if require_adjusted and any(raw for _,raw in rows):
            reasons.append("UNADJUSTED_OHLC")
        if reasons:blocked.append({"symbol":symbol,"sessions":len(rows),"reasons":reasons})
        else:eligible.append({"symbol":symbol,"sessions":len(rows),
                              "first_date":rows[0][0],"last_date":rows[-1][0]})
    return {"input_files":files,"rows":counts["rows"],
            "unique_stock_sessions":len(seen),
            "symbols":len(by_symbol),"source_ids":sorted(sources),
            "invalid_rows":invalid[:20],"invalid_count":len(invalid),
            "collisions":collisions[:20],"collision_count":len(collisions),
            "eligible_symbols":eligible if not invalid and not collisions else [],
            "blocked_symbols":blocked,
            "research_eligible":bool(eligible) and not invalid and not collisions,
            "require_adjusted":require_adjusted,
            "limitations":["Raw NSE OHLC must be corporate-action adjusted and independently reviewed",
                           "Missing sessions require benchmark-calendar alignment before backtest",
                           "Approval flag in reference input does not prove source authenticity"]}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("exports",nargs="+");p.add_argument("--min-sessions",type=int,default=75)
    p.add_argument("--output",required=True)
    a=p.parse_args()
    report=evaluate_verified_exports(a.exports,min_sessions=a.min_sessions)
    Path(a.output).write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"research_eligible":report["research_eligible"],
                      "eligible_symbols":len(report["eligible_symbols"]),
                      "blocked_symbols":len(report["blocked_symbols"]),
                      "collisions":report["collision_count"]},indent=2))
