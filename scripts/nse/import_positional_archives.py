"""Offline import of lawfully obtained NSE daily archives into a private research directory.

No network requests or redistribution. Input directory layout:
  fo/YYYY-MM-DD.csv or .zip; cash/YYYY-MM-DD.csv or .zip
Futures accepts legacy or UDiFF; cash accepts security-wise full bhavcopy.
Run positional_backtest.py --root <output> after import.
"""
import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import math
import zipfile
from pathlib import Path

try:
    from .fetch_cash_delivery import parse_cash_delivery_csv
except ImportError:
    from fetch_cash_delivery import parse_cash_delivery_csv


def read_csv(path):
    payload = path.read_bytes()
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            names = [x for x in archive.namelist() if x.lower().endswith(".csv")]
            if len(names) != 1:
                raise ValueError("ZIP must contain exactly one CSV")
            return archive.read(names[0]), hashlib.sha256(payload).hexdigest()
    return payload, hashlib.sha256(payload).hexdigest()


def normalize(row):
    return {"".join(c for c in k.lower() if c.isalnum()): str(v or "").strip()
            for k, v in row.items() if k is not None}


def pick(r, *keys):
    return next((r[k] for k in keys if r.get(k) not in (None, "", "-")), "")


def date(raw):
    for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%d-%b-%y", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return dt.datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            pass
    raise ValueError("Invalid date: "+raw)


def numeric(raw, optional=False):
    if optional and not raw:
        return None
    val = float(raw.replace(",", ""))
    if not math.isfinite(val):
        raise ValueError("Nonfinite numeric field")
    return val


def parse_futures(payload, day):
    result, seen = [], set()
    for raw in csv.DictReader(io.StringIO(payload.decode("utf-8-sig"))):
        r = normalize(raw)
        kind = pick(r, "fininstrmtp", "instrument").upper()
        if kind not in ("STF", "FUTSTK", "IDF", "FUTIDX"):
            continue
        symbol = pick(r, "tckrsymb", "symbol").upper()
        trade = date(pick(r, "bizdt", "timestamp", "trddt"))
        expiry = date(pick(r, "xprydt", "expirydt"))
        if not symbol or trade != day or expiry < day or (symbol, expiry) in seen:
            raise ValueError("Invalid/duplicate contract: "+symbol)
        seen.add((symbol, expiry))
        settlement = numeric(pick(r, "sttlmpric", "settlepr"))
        oi = numeric(pick(r, "opnintrst", "openint"))
        delta = numeric(pick(r, "chnginopnintrst", "chginoi"), True)
        volume = numeric(pick(r, "ttltradgvol", "contracts"), True)
        if settlement <= 0 or oi < 0 or (delta is not None and oi-delta < 0) or (volume is not None and volume < 0):
            raise ValueError("Invalid settlement/OI/volume")
        result.append(dict(symbol=symbol,tradeDate=trade,expiryDate=expiry,instrumentType=kind,
            futuresClose=settlement,spotClose=numeric(pick(r,"undrlygpric","underlyingvalue"),True),
            openInterest=oi,changeOpenInterest=delta,volume=volume,
            openPrice=numeric(pick(r,"opnpric","open"),True),
            highPrice=numeric(pick(r,"hghpric","high"),True),
            lowPrice=numeric(pick(r,"lwpric","low"),True),
            closePrice=numeric(pick(r,"clspric","close"),True),
            lotSize=numeric(pick(r,"newbrdlotqty","marketlot"),True)))
    if not result:
        raise ValueError("No futures observations")
    return result


def parse_options(payload, day, stock_only=False):
    result, seen = [], set()
    for raw in csv.DictReader(io.StringIO(payload.decode("utf-8-sig"))):
        r=normalize(raw)
        kind=pick(r,"fininstrmtp","instrument").upper()
        if kind not in (("STO","OPTSTK") if stock_only else ("STO","OPTSTK","IDO","OPTIDX")):
            continue
        symbol=pick(r,"tckrsymb","symbol").upper()
        trade=date(pick(r,"bizdt","timestamp","trddt"))
        expiry=date(pick(r,"xprydt","expirydt"))
        side=pick(r,"optntp","opttp","opttype","optiontyp").upper()
        strike=numeric(pick(r,"strkpric","strikepr"))
        oi=numeric(pick(r,"opnintrst","openint"))
        delta=numeric(pick(r,"chnginopnintrst","chginoi"),True)
        volume=numeric(pick(r,"ttltradgvol","contracts"),True)
        key=(symbol,expiry,strike,side)
        if not symbol or trade!=day or expiry<day or side not in ("CE","PE") or strike<=0 or key in seen:
            raise ValueError("Invalid/duplicate options identity: "+symbol)
        if oi<0 or (delta is not None and oi-delta<0) or (volume is not None and volume<0):
            raise ValueError("Invalid options OI or volume")
        seen.add(key)
        result.append(dict(symbol=symbol,tradeDate=trade,expiryDate=expiry,instrumentType=kind,
            optionType=side,strike=strike,openInterest=oi,changeOpenInterest=delta,volume=volume,
            closePrice=numeric(pick(r,"clspric","close"),True),
            settlementPrice=numeric(pick(r,"sttlmpric","settlepr"),True),
            lotSize=numeric(pick(r,"newbrdlotqty","marketlot"),True)))
    if not result:
        raise ValueError("No options observations")
    return result


def parse_cash(payload, day):
    rows = parse_cash_delivery_csv(payload, dt.date.fromisoformat(day))
    raw_by_symbol = {}
    for raw in csv.DictReader(io.StringIO(payload.decode("utf-8-sig"))):
        r = normalize(raw)
        if pick(r,"series").upper() != "EQ":
            continue
        symbol = pick(r,"symbol").upper()
        if symbol in raw_by_symbol:
            raise ValueError("Duplicate cash symbol: "+symbol)
        raw_by_symbol[symbol] = r
    for row in rows:
        r = raw_by_symbol[row["symbol"].upper()]
        row["openPrice"] = numeric(pick(r,"openprice"),True)
        row["highPrice"] = numeric(pick(r,"highprice"),True)
        row["lowPrice"] = numeric(pick(r,"lowprice"),True)
        vals = [row[k] for k in ("openPrice","highPrice","lowPrice","closePrice")]
        if all(v is not None for v in vals):
            o,h,l,c=vals
            if min(vals)<=0 or h<max(o,c) or l>min(o,c):
                raise ValueError("Invalid cash OHLC: "+row["symbol"])
    return rows


def supplement_cash(existing, incoming, digest):
    """Only fill missing OHLC from identical stock/date/close observations.
    Do not replace price, volume or delivery history or valid existing OHLC.
    A mismatch is retained as a conflict, never reconciled by guessing.
    """
    if existing.get("marketDate")!=incoming.get("marketDate"):
        raise ValueError("Supplement date mismatch")
    def keyed(rows):
        result={}
        for row in rows:
            key=(row.get("symbol"),row.get("series"),row.get("tradeDate"))
            if None in key or key in result:raise ValueError("Invalid duplicate identity")
            result[key]=row
        return result
    original=keyed(existing["rows"])
    source=keyed(incoming["rows"])
    filled=conflicts=0
    for key,row in original.items():
        other=source.get(key)
        if other is None:continue
        if not isinstance(row.get("closePrice"),(int,float)) or row["closePrice"]!=other.get("closePrice"):
            conflicts+=1
            continue
        def complete(r):
            vals=[r.get(k) for k in ("openPrice","highPrice","lowPrice","closePrice")]
            return all(isinstance(v,(int,float)) and math.isfinite(v) and v>0 for v in vals) and vals[2]<=min(vals[0],vals[3])<=max(vals[0],vals[3])<=vals[1]
        if complete(row):
            if complete(other) and any(row[k]!=other[k] for k in ("openPrice","highPrice","lowPrice")):conflicts+=1
            continue
        if not complete(other):continue
        if any(row.get(k) is not None and row.get(k)!=other[k] for k in ("openPrice","highPrice","lowPrice")):
            conflicts+=1
            continue
        for k in ("openPrice","highPrice","lowPrice"):row[k]=other[k]
        row["ohlcStatus"]="AVAILABLE"
        row["ohlcSupplementSha256"]=digest
        filled+=1
    return filled,conflicts


def ingest(source, root, supplement_ohlc=False):
    report = {}
    for kind, folder, parser in (("fo","nse-fo-history",parse_futures),
                                 ("cash","nse-cash-delivery",parse_cash),
                                 ("fo","nse-options-history",parse_options)):
        out = root / folder
        out.mkdir(parents=True, exist_ok=True)
        stats = {"imported":0,"existing":0,"supplemented_ohlc_rows":0,"supplement_conflicts":0,"rejected":[]}
        for path in sorted((source/kind).glob("*")):
            if path.suffix.lower() not in (".csv",".zip"):
                continue
            try:
                day=dt.date.fromisoformat(path.stem).isoformat()
                dest=out/(day+".json")
                if dest.exists():
                    stats["existing"]+=1
                    if kind=="cash" and supplement_ohlc:
                        payload,digest=read_csv(path)
                        existing=json.loads(dest.read_text())
                        filled,conflicts=supplement_cash(existing,dict(marketDate=day,rows=parser(payload,day)),digest)
                        stats["supplemented_ohlc_rows"]+=filled
                        stats["supplement_conflicts"]+=conflicts
                        if filled:
                            tmp=dest.with_suffix(".tmp")
                            tmp.write_text(json.dumps(existing,separators=(",",":"),allow_nan=False))
                            tmp.replace(dest)
                    continue
                payload,digest=read_csv(path)
                rows=parser(payload,day)
                record=dict(source="User-authorized offline NSE archive",fileName=path.name,
                    sourceSha256=digest,marketDate=day,rowCount=len(rows),rows=rows)
                tmp=dest.with_suffix(".tmp")
                tmp.write_text(json.dumps(record,separators=(",",":"),allow_nan=False))
                tmp.replace(dest)
                stats["imported"]+=1
            except (ValueError, OSError, KeyError, zipfile.BadZipFile) as exc:
                stats["rejected"].append(dict(file=path.name,reason=str(exc)))
        dates=sorted((p.stem for p in out.glob("????-??-??.json")),reverse=True)
        (out/"index.json").write_text(json.dumps(dict(count=len(dates),dates=[
            dict(marketDate=d,path=d+".json") for d in dates]),indent=2))
        stats["total_sessions"]=len(dates)
        report[folder]=stats
    return report


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--supplement-cash-ohlc",action="store_true",help="Fill only missing matched OHLC in private archive")
    a=p.parse_args()
    # Prevent accidentally importing restricted raw data into public Pages.
    if "public" in a.root.resolve().parts:
        p.error("Use a private research directory outside public/")
    report=ingest(a.source,a.root,a.supplement_cash_ohlc)
    print(json.dumps(report,indent=2))
    if any(v["rejected"] for v in report.values()):
        raise SystemExit(1)
