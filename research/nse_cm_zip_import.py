"""Safely parse locally downloaded NSE CM UDiFF ZIP archives.

No network download and no extraction to disk. ZIP member must be a single
regular CSV with an expected name; raw OHLC remains unadjusted.
"""
import csv
import io
import re
import zipfile
from datetime import date
from math import isfinite
from pathlib import Path

EXPECTED=re.compile(r"BhavCopy_NSE_CM_0_0_0_(\d{8})_F_0000\.csv",re.I)
REQUIRED=("TradDt","TckrSymb","SctySrs","OpnPric","HghPric","LwPric","ClsPric")

def import_zip(path,*,symbol=None,max_csv_bytes=30_000_000):
    if max_csv_bytes<=0:
        raise ValueError("Invalid size limit")
    with zipfile.ZipFile(path) as z:
        members=[i for i in z.infolist() if not i.is_dir()]
        if len(members)!=1:
            raise ValueError("ZIP must contain exactly one CSV")
        member=members[0]
        m=EXPECTED.fullmatch(member.filename)
        if not m or member.file_size>max_csv_bytes or member.file_size==0:
            raise ValueError("Unexpected archive member or size")
        expected_date=date(int(m[1][:4]),int(m[1][4:6]),int(m[1][6:8])).isoformat()
        with z.open(member) as f:
            data=f.read(max_csv_bytes+1)
        if len(data)>max_csv_bytes:
            raise ValueError("CSV exceeds size limit")
    reader=csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
    if not set(REQUIRED).issubset(reader.fieldnames or []):
        raise ValueError("NSE CM UDiFF schema mismatch")
    rows=[];seen=set()
    for raw in reader:
        if raw["SctySrs"].strip()!="EQ":
            continue
        sym=raw["TckrSymb"].strip()
        if symbol is not None and sym!=symbol:
            continue
        if not sym:
            raise ValueError("Empty EQ symbol")
        trading_date=date.fromisoformat(raw["TradDt"].strip()).isoformat()
        if trading_date!=expected_date:
            raise ValueError("Archive filename and row trading date mismatch")
        if sym in seen:
            raise ValueError("Duplicate EQ symbol")
        seen.add(sym)
        o,h,l,c=(float(raw[k]) for k in ("OpnPric","HghPric","LwPric","ClsPric"))
        if not all(isfinite(v) and v>0 for v in (o,h,l,c)) or not (l<=o<=h and l<=c<=h):
            raise ValueError("Invalid raw OHLC")
        rows.append({"date":trading_date,"symbol":sym,"open":o,"high":h,
                     "low":l,"close":c,"adjusted":False,"source_format":"NSE_CM_UDIFF_RAW"})
    return sorted(rows,key=lambda x:x["symbol"])

if __name__=="__main__":
    import argparse,json
    from nse_cm_import import write_raw_csv
    p=argparse.ArgumentParser()
    p.add_argument("zip_file");p.add_argument("--symbol")
    p.add_argument("--output",required=True)
    a=p.parse_args()
    rows=import_zip(a.zip_file,symbol=a.symbol)
    write_raw_csv(rows,a.output)
    print(json.dumps({"rows":len(rows),"adjusted":False,
                      "warning":"Raw NSE prices cannot enter verified adjusted-price backtests"}))
