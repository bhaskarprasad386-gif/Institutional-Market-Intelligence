"""Audit original NSE annual equity ZIP duplicate price conflicts.

Report only; never silently choose first/last duplicate or adjust prices.
"""
import argparse
import csv
import io
import json
import zipfile
from collections import defaultdict

FIELDS=("OPENING PRICE","HIGH PRICE","LOW PRICE","CLOSING PRICE")
def audit_equity_zip(path,year):
    member=f"EQUITY_{year}/EQUITY_{year}_YEARLY.csv"
    groups=defaultdict(list)
    with zipfile.ZipFile(path) as z:
        info=z.getinfo(member)
        if info.file_size>200_000_000:
            raise ValueError("Annual equity CSV exceeds size limit")
        with z.open(member) as stream:
            reader=csv.DictReader(io.TextIOWrapper(stream,encoding="utf-8-sig",newline=""))
            for row in reader:
                if row["SERIES"].strip()!="EQ":
                    continue
                key=(row["SYMBOL"].strip(),row["TIMESTAMP"].strip())
                groups[key].append(tuple(row[f].strip() for f in FIELDS))
    duplicated={k:v for k,v in groups.items() if len(v)>1}
    conflicts={k:v for k,v in duplicated.items() if len(set(v))>1}
    return {"year":year,"unique_stock_sessions":len(groups),
            "repeated_stock_sessions":len(duplicated),
            "extra_duplicate_rows":sum(len(v)-1 for v in duplicated.values()),
            "conflicting_stock_sessions":len(conflicts),
            "identical_only_stock_sessions":len(duplicated)-len(conflicts),
            "examples":[{"symbol":k[0],"date":k[1],"prices":v[:2]}
                        for k,v in sorted(conflicts.items())[:10]],
            "safe_to_autodeduplicate":not conflicts,
            "backtest_eligible_without_reconciliation":not conflicts}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("zip_path");p.add_argument("--year",type=int,required=True)
    a=p.parse_args()
    print(json.dumps(audit_equity_zip(a.zip_path,a.year),indent=2))
