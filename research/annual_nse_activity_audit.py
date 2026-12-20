"""Diagnose NSE annual EQ duplicate rows using volume/trades evidence.

A dominant row is only a *candidate*, not a certified consolidated bar.
No silent replacement of conflicting OHLC and no eligibility promotion.
"""
import csv
import io
import zipfile
from collections import defaultdict
from datetime import datetime
from math import isfinite

def audit_dominance(path,year,*,min_volume_ratio=10):
    if min_volume_ratio<=1:
        raise ValueError("min_volume_ratio must exceed 1")
    member=f"EQUITY_{year}/EQUITY_{year}_YEARLY.csv"
    grouped=defaultdict(list)
    with zipfile.ZipFile(path) as z:
        info=z.getinfo(member)
        if info.file_size>200_000_000:
            raise ValueError("Uncompressed CSV too large")
        with z.open(info) as f:
            for row in csv.DictReader(io.TextIOWrapper(f,encoding="utf-8-sig",newline="")):
                if row["SERIES"].strip()!="EQ":
                    continue
                d=datetime.strptime(row["TIMESTAMP"].strip().upper(),"%d-%b-%y").date()
                if d.year!=year:
                    raise ValueError("Year mismatch")
                prices=tuple(float(row[k]) for k in ("OPENING PRICE","HIGH PRICE","LOW PRICE","CLOSING PRICE"))
                if not all(isfinite(p) and p>0 for p in prices):
                    raise ValueError("Invalid price")
                o,h,l,c=prices
                if not(l<=o<=h and l<=c<=h):
                    raise ValueError("Invalid OHLC")
                qty=float(row["TOT TRADED QTY"])
                trades=float(row["TOTAL TRADES"])
                if not all(isfinite(x) and x>=0 for x in (qty,trades)):
                    raise ValueError("Invalid activity")
                grouped[(row["SYMBOL"].strip(),d.isoformat())].append((prices,qty,trades))
    conflicts=0;dominant=0;ambiguous=0;identical=0;examples=[]
    for (symbol,d),records in sorted(grouped.items()):
        if len(records)<2:
            continue
        if len({r[0] for r in records})==1:
            identical+=1
            continue
        conflicts+=1
        ranked=sorted(records,key=lambda r:r[1],reverse=True)
        top,second=ranked[:2]
        strong=(top[1]>=min_volume_ratio*max(second[1],1)
                and top[2]>=min_volume_ratio*max(second[2],1))
        dominant+=int(strong);ambiguous+=int(not strong)
        if len(examples)<12:
            examples.append({"symbol":symbol,"date":d,"candidate":list(top),
                             "other":list(second),"dominant_activity":strong})
    return {"year":year,"stock_sessions":len(grouped),"conflicting_sessions":conflicts,
            "identical_duplicate_sessions":identical,
            "dominant_activity_candidates":dominant,
            "ambiguous_conflicts":ambiguous,
            "certified_resolved_conflicts":0,
            "backtest_eligible":conflicts==0,
            "note":"Activity dominance does not establish official consolidated OHLC.",
            "examples":examples}
if __name__=="__main__":
    import argparse,json
    p=argparse.ArgumentParser()
    p.add_argument("zip_path");p.add_argument("--year",type=int,required=True)
    a=p.parse_args()
    print(json.dumps(audit_dominance(a.zip_path,a.year),indent=2))
