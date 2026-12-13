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
import os
import tempfile
import re
import zipfile
from pathlib import Path

try:
    from .fetch_cash_delivery import parse_cash_delivery_csv
except ImportError:
    from fetch_cash_delivery import parse_cash_delivery_csv


MAX_ARCHIVE_BYTES=32*1024*1024
MAX_CSV_BYTES=160*1024*1024

def read_csv(path):
    limit=MAX_ARCHIVE_BYTES if path.suffix.lower()==".zip" else MAX_CSV_BYTES
    with path.open("rb") as f:
        payload=f.read(limit+1)
    if len(payload)>limit:raise ValueError("Archive exceeds size bound")
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            names = [x for x in archive.namelist() if x.lower().endswith(".csv")]
            if len(names) != 1:
                raise ValueError("ZIP must contain exactly one CSV")
            info=archive.getinfo(names[0])
            if info.file_size>MAX_CSV_BYTES:raise ValueError("CSV exceeds decompression bound")
            with archive.open(info) as f:
                csv_payload=f.read(MAX_CSV_BYTES+1)
            if len(csv_payload)>MAX_CSV_BYTES:raise ValueError("CSV exceeds decompression bound")
            return csv_payload, hashlib.sha256(payload).hexdigest()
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


def supplement_cash(existing, incoming, digest, missing_symbols=()):
    """Stage exact-match OHLC updates; reject the entire session on conflict.
    Raw import may also restore absent EQ rows for verified same-day F&O
    symbols. Existing price, volume and delivery fields are never overwritten.
    """
    day=existing.get("marketDate")
    if not day or day!=incoming.get("marketDate"):
        raise ValueError("Supplement date mismatch")
    def keyed(rows):
        result={}
        for row in rows:
            key=(row.get("symbol"),row.get("series"),row.get("tradeDate"))
            if not key[0] or key[1]!="EQ" or key[2]!=day or key in result:
                raise ValueError("Invalid duplicate or mismatched cash identity")
            result[key]=dict(row)
        return result
    def complete(r):
        vals=[r.get(k) for k in ("openPrice","highPrice","lowPrice","closePrice")]
        return all(type(v) in (int,float) and math.isfinite(v) and v>0 for v in vals) and vals[2]<=min(vals[0],vals[3])<=max(vals[0],vals[3])<=vals[1]
    original=keyed(existing["rows"])
    source=keyed(incoming["rows"])
    filled=conflicts=0
    for key,row in original.items():
        other=source.get(key)
        if other is None:continue
        if type(row.get("closePrice")) not in (int,float) or row["closePrice"]!=other.get("closePrice"):
            conflicts+=1
            continue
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
    if conflicts:return 0,conflicts
    wanted=set(missing_symbols)
    for key,row in source.items():
        if key in original or key[0] not in wanted or not complete(row):continue
        row["ohlcStatus"]="AVAILABLE"
        row["ohlcSupplementSha256"]=digest
        original[key]=row
        filled+=1
    if filled:
        existing["rows"]=list(original.values())
        existing["rowCount"]=len(original)
    return filled,0


def archive_day(path,kind):
    """Accept original exchange filenames or explicit ISO-date names.
    File content still has to match the inferred date."""
    name=path.name
    m=re.fullmatch(r"(\d{4}-\d{2}-\d{2})\.(?:csv|zip)",name,re.I)
    if m:return dt.date.fromisoformat(m[1]).isoformat()
    patterns=(
        ((r"BhavCopy_NSE_FO_0_0_0_(\d{8})_F_0000\.csv\.zip","%Y%m%d"),
         (r"fo(\d{2}[A-Za-z]{3}\d{4})bhav\.csv(?:\.zip)?","%d%b%Y"))
        if kind=="fo" else
        ((r"sec_bhavdata_full_(\d{8})\.csv(?:\.zip)?","%d%m%Y"),))
    for regex,fmt in patterns:
        m=re.fullmatch(regex,name,re.I)
        if m:return dt.datetime.strptime(m[1],fmt).date().isoformat()
    raise ValueError("Unsupported archive filename: "+name)

def private_root(root):
    if "public" in root.resolve().parts:
        raise ValueError("Use a private research directory outside public/")

def atomic_json(path,record):
    if path.is_symlink():raise ValueError("Archive destination symlink unsupported")
    with tempfile.NamedTemporaryFile(dir=path.parent,mode="w",encoding="utf-8",delete=False) as f:
        tmp=Path(f.name)
        json.dump(record,f,separators=(",",":"),allow_nan=False)
        f.flush();os.fsync(f.fileno())
    try:
        os.replace(tmp,path)
        fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)
    finally:tmp.unlink(missing_ok=True)

def validated_option_rows(record,day):
    """Structural stock-options validation, not a PCR/IV coverage guarantee."""
    rows=record.get("rows")
    if record.get("marketDate")!=day or not isinstance(rows,list) or not rows:
        raise ValueError("Missing or mismatched options session")
    if "rowCount" in record and record["rowCount"]!=len(rows):
        raise ValueError("Options row count mismatch")
    result={}
    def finite(v):
        return type(v) in (int,float) and math.isfinite(v)
    for r in rows:
        if not isinstance(r,dict):raise ValueError("Invalid option row")
        symbol=r.get("symbol");expiry=r.get("expiryDate");side=r.get("optionType")
        strike=r.get("strike");oi=r.get("openInterest");delta=r.get("changeOpenInterest")
        if (not isinstance(symbol,str) or not symbol.strip() or r.get("tradeDate")!=day
            or r.get("instrumentType") not in ("STO","OPTSTK")
            or not isinstance(expiry,str) or dt.date.fromisoformat(expiry).isoformat()!=expiry or expiry<day
            or side not in ("CE","PE") or not finite(strike) or strike<=0 or not finite(oi) or oi<0):
            raise ValueError("Invalid stock option identity or OI")
        if delta is not None and (not finite(delta) or oi-delta<0):raise ValueError("Invalid option OI change")
        for k in ("volume","closePrice","settlementPrice","lotSize"):
            v=r.get(k)
            if v is not None and (not finite(v) or v<0):raise ValueError("Invalid option numeric field")
        key=(symbol,expiry,strike,side)
        if key in result:raise ValueError("Duplicate stock option identity")
        result[key]=r
    return result

def ingest(source, root, supplement_ohlc=False):
    private_root(root)
    report = {}
    for kind, folder, parser in (("fo","nse-fo-history",parse_futures),
                                 ("cash","nse-cash-delivery",parse_cash),
                                 ("fo","nse-options-history",lambda payload,day:parse_options(payload,day,stock_only=True))):
        out = root / folder
        if out.is_symlink() or (source/kind).is_symlink():raise ValueError("Archive directory symlink unsupported")
        out.mkdir(parents=True, exist_ok=True)
        stats = {"imported":0,"existing":0,"supplemented_ohlc_rows":0,"supplement_conflicts":0,"rejected":[]}
        grouped={}
        for path in sorted((source/kind).glob("*")):
            if not path.is_file() or path.suffix.lower() not in (".csv",".zip"):continue
            if path.is_symlink():
                stats["rejected"].append(dict(file=path.name,reason="Raw archive symlink unsupported"));continue
            try:grouped.setdefault(archive_day(path,kind),[]).append(path)
            except ValueError as exc:stats["rejected"].append(dict(file=path.name,reason=str(exc)))
        for day,paths in sorted(grouped.items()):
            if len(paths)!=1:
                stats["rejected"].append(dict(file="; ".join(p.name for p in paths),reason="Ambiguous duplicate session input"))
                continue
            path=paths[0]
            try:
                dest=out/(day+".json")
                if dest.is_symlink():raise ValueError("Archive destination symlink unsupported")
                if dest.exists():
                    stats["existing"]+=1
                    if kind=="cash" and supplement_ohlc:
                        payload,digest=read_csv(path)
                        existing=json.loads(dest.read_text())
                        fo_path=root/"nse-fo-history"/(day+".json")
                        symbols=set()
                        if fo_path.exists():
                            if fo_path.is_symlink():raise ValueError("Futures session symlink unsupported")
                            fo=json.loads(fo_path.read_text())
                            if fo.get("marketDate")!=day:raise ValueError("Futures date mismatch")
                            symbols={row["symbol"] for row in fo["rows"] if row.get("tradeDate")==day and row.get("instrumentType") in ("STF","FUTSTK")}
                        filled,conflicts=supplement_cash(existing,dict(marketDate=day,rows=parser(payload,day)),digest,symbols)
                        stats["supplemented_ohlc_rows"]+=filled
                        stats["supplement_conflicts"]+=conflicts
                        if filled:
                            atomic_json(dest,existing)
                    elif folder=="nse-options-history":
                        # Never silently skip a corrupt or truncated existing file.
                        # Retain it for operator review, without an automatic overwrite.
                        payload,digest=read_csv(path)
                        original=validated_option_rows(json.loads(dest.read_text()),day)
                        incoming=validated_option_rows(dict(marketDate=day,rows=parser(payload,day)),day)
                        if original!=incoming:
                            raise ValueError("Existing option archive differs from validated raw session; review required")
                    continue
                payload,digest=read_csv(path)
                rows=parser(payload,day)
                record=dict(source="User-authorized offline NSE archive",fileName=path.name,
                    sourceSha256=digest,marketDate=day,rowCount=len(rows),rows=rows)
                if folder=="nse-options-history":validated_option_rows(record,day)
                atomic_json(dest,record)
                stats["imported"]+=1
            except (ValueError, OSError, KeyError, RuntimeError, zipfile.BadZipFile) as exc:
                stats["rejected"].append(dict(file=path.name,reason=str(exc)))
        dates=sorted((p.stem for p in out.glob("????-??-??.json")),reverse=True)
        if any(p.is_symlink() for p in out.glob("????-??-??.json")):
            raise ValueError("Indexed session symlink unsupported")
        atomic_json(out/"index.json",dict(count=len(dates),dates=[
            dict(marketDate=d,path=d+".json") for d in dates]))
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
