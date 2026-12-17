"""Normalize an explicitly supplied NSE index historical CSV.

Accepts common NSE index export headers, requires the index name to be
NIFTY 50 on every row and rejects duplicate/malformed trading dates.
No network fetch; source provenance must be verified separately.
"""
import csv
from datetime import datetime
from math import isfinite
from pathlib import Path

def _date(value):
    value=value.strip()
    for fmt in ("%d-%b-%Y","%d-%B-%Y","%Y-%m-%d","%d/%m/%Y"):
        try:
            return datetime.strptime(value,fmt).date().isoformat()
        except ValueError:
            pass
    raise ValueError("Unsupported index trading date "+value)

def parse_nifty50_index(path):
    with Path(path).open(newline="",encoding="utf-8-sig") as f:
        reader=csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError("Empty index CSV")
        mapping={name.strip().lower():name for name in reader.fieldnames}
        def column(*names):
            for name in names:
                if name.lower() in mapping:
                    return mapping[name.lower()]
            raise ValueError("Missing index CSV column: "+names[0])
        index=column("Index Name","Index")
        day=column("Index Date","Date")
        close=column("Closing Index Value","Close")
        seen=set();rows=[]
        for raw in reader:
            name=raw[index].strip().upper()
            if name not in ("NIFTY 50","NIFTY50"):
                raise ValueError("Unexpected benchmark index "+name)
            d=_date(raw[day])
            if d in seen:
                raise ValueError("Duplicate benchmark date")
            seen.add(d)
            v=float(raw[close].replace(",","").strip())
            if not isfinite(v) or v<=0:
                raise ValueError("Invalid benchmark close")
            rows.append({"date":d,"close":v})
    if not rows:
        raise ValueError("No benchmark sessions")
    return sorted(rows,key=lambda row:row["date"])

def write_benchmark_csv(rows,path):
    with Path(path).open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=("date","close"))
        w.writeheader();w.writerows(rows)

if __name__=="__main__":
    import argparse,json
    p=argparse.ArgumentParser()
    p.add_argument("input_csv");p.add_argument("--output",required=True)
    a=p.parse_args()
    rows=parse_nifty50_index(a.input_csv)
    write_benchmark_csv(rows,a.output)
    print(json.dumps({"sessions":len(rows),"benchmark":"NIFTY 50",
                      "provenance_verified":False}))
