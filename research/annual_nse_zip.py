"""Read user-supplied NSE annual historical ZIP formats, without extraction.

These are raw exchange prices, not corporate-action adjusted. Duplicate
symbol/date rows are rejected rather than arbitrarily choosing a price.
"""
import csv
import io
import zipfile
from datetime import datetime
from math import isfinite

def _day(v):
    return datetime.strptime(v.strip().upper(),"%d-%b-%y").date().isoformat()

def _num(v):
    n=float(v.replace(",","").strip())
    if not isfinite(n) or n<=0:
        raise ValueError("Invalid positive price")
    return n

def _rows(path,year,kind):
    name=f"{kind}_{year}/{kind}_{year}_YEARLY.csv"
    with zipfile.ZipFile(path) as z:
        info=z.getinfo(name)
        if info.file_size>150_000_000:
            raise ValueError("Archive CSV exceeds safety limit")
        with z.open(info) as f:
            payload=f.read(150_000_001)
    if len(payload)>150_000_000:
        raise ValueError("Archive CSV exceeds safety limit")
    return csv.DictReader(io.StringIO(payload.decode("utf-8-sig")))

def equity_rows(path,year,*,symbol):
    out=[];seen=set()
    for row in _rows(path,year,"EQUITY"):
        if row["SYMBOL"].strip()!=symbol or row["SERIES"].strip()!="EQ":
            continue
        d=_day(row["TIMESTAMP"])
        if not d.startswith(str(year)+"-"):
            raise ValueError("Unexpected equity year")
        if d in seen:
            raise ValueError("Duplicate EQ symbol/date; manual source reconciliation required: "+d)
        seen.add(d)
        o,h,l,c=(_num(row[k]) for k in ("OPENING PRICE","HIGH PRICE","LOW PRICE","CLOSING PRICE"))
        if not(l<=o<=h and l<=c<=h):
            raise ValueError("Invalid equity OHLC")
        out.append({"date":d,"symbol":symbol,"open":o,"high":h,"low":l,
                    "close":c,"adjusted":False})
    return sorted(out,key=lambda x:x["date"])

def nifty50_rows(path,year):
    out=[];seen=set()
    for row in _rows(path,year,"INDEX"):
        if row["Index"].strip().upper()!="NIFTY 50":
            continue
        d=_day(row["Date"])
        if not d.startswith(str(year)+"-"):
            raise ValueError("Unexpected index year")
        if d in seen:
            raise ValueError("Duplicate NIFTY 50 date")
        seen.add(d)
        o,h,l,c=(_num(row[k]) for k in ("Open","High","Low","Close"))
        if not(l<=o<=h and l<=c<=h):
            raise ValueError("Invalid index OHLC")
        out.append({"date":d,"open":o,"high":h,"low":l,"close":c})
    return sorted(out,key=lambda x:x["date"])
