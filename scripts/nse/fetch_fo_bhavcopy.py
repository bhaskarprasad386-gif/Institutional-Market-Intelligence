#!/usr/bin/env python3
"""Fetch official NSE F&O UDiFF EOD bhavcopy and publish latest + dated history."""
import argparse
import csv
import datetime as dt
import io
import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

OUT = Path("public/data/nse-fo-latest.json")
HISTORY_DIR = Path("public/data/nse-fo-history")
HISTORY_INDEX = HISTORY_DIR / "index.json"
BASE = "https://nsearchives.nseindia.com/content/fo"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
    "Accept": "application/zip,application/octet-stream,*/*",
    "Referer": "https://www.nseindia.com/",
}
MAX_ZIP_BYTES=32*1024*1024
MAX_CSV_BYTES=160*1024*1024
FUTURES_INSTRUMENT_TYPES = {"IDF", "STF", "FUTIDX", "FUTSTK"}


def norm(value):
    return "".join(ch for ch in str(value).lower() if ch.isalnum())


def pick(row, *names):
    lookup = {norm(k): v for k, v in row.items()}
    for name in names:
        value = lookup.get(norm(name))
        if value is not None and str(value).strip() not in ("", "-"):
            return str(value).strip()
    return ""


def parse_date(value):
    value = str(value or "").strip()
    for fmt in ("%d-%b-%Y", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d%m%Y"):
        try:
            return dt.datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            pass
    return ""


def fetch_for_date(day, options_output=None):
    stamp = day.strftime("%Y%m%d")
    filename = f"BhavCopy_NSE_FO_0_0_0_{stamp}_F_0000.csv.zip"
    url = f"{BASE}/{filename}"
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=45) as response:
        payload = response.read(MAX_ZIP_BYTES+1)
    if len(payload)>MAX_ZIP_BYTES:raise ValueError("F&O archive exceeds size bound")
    if not payload.startswith(b"PK"):
        raise ValueError(f"NSE returned a non-ZIP response for {stamp}")
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        csv_names = [name for name in archive.namelist() if name.lower().endswith(".csv")]
        if len(csv_names)!=1:
            raise ValueError(f"Expected exactly one CSV in NSE archive for {stamp}")
        if archive.getinfo(csv_names[0]).file_size>MAX_CSV_BYTES:
            raise ValueError("F&O CSV exceeds decompression bound")
        with archive.open(csv_names[0]) as handle:
            text = io.TextIOWrapper(handle, encoding="utf-8-sig", newline="")
            reader = csv.DictReader(text)
            rows = []
            instrument_counts = {}
            rejection_counts = {
                "missing_symbol": 0, "invalid_trade_date": 0, "invalid_expiry_date": 0,
                "missing_settlement": 0, "missing_underlying": 0, "missing_open_interest": 0,
            }
            sample_values = {}
            for raw in reader:
                instrument = pick(raw, "FinInstrmTp", "Instrument Type").upper()
                if instrument:
                    instrument_counts[instrument] = instrument_counts.get(instrument, 0) + 1
                if instrument not in FUTURES_INSTRUMENT_TYPES:
                    continue
                symbol = pick(raw, "TckrSymb", "Symbol")
                trade_date_raw = pick(raw, "BizDt", "Business Date")
                expiry_raw = pick(raw, "XpryDt", "Expiry Date")
                settle = pick(raw, "SttlmPric", "Settlement Price")
                underlying = pick(raw, "UndrlygPric", "Underlying Price")
                oi = pick(raw, "OpnIntrst", "Open Interest")
                trade_date = parse_date(trade_date_raw)
                expiry = parse_date(expiry_raw)
                missing = []
                for key, value in (
                    ("missing_symbol", symbol), ("invalid_trade_date", trade_date),
                    ("invalid_expiry_date", expiry), ("missing_settlement", settle),
                    ("missing_underlying", underlying), ("missing_open_interest", oi),
                ):
                    if not value:
                        rejection_counts[key] += 1
                        missing.append(key)
                if missing:
                    if len(sample_values) < 3:
                        sample_values[str(len(sample_values) + 1)] = {
                            "headers": list(raw.keys()), "instrumentType": instrument,
                            "values": {"symbol": symbol, "BizDt": trade_date_raw, "XpryDt": expiry_raw,
                                       "SttlmPric": settle, "UndrlygPric": underlying, "OpnIntrst": oi},
                            "missing": missing,
                        }
                    continue
                rows.append({
                    "symbol": symbol, "tradeDate": trade_date, "expiryDate": expiry,
                    "instrumentType": instrument, "futuresClose": settle, "spotClose": underlying,
                    "openInterest": oi,
                    "changeOpenInterest": pick(raw, "ChngInOpnIntrst", "Change in Open Interest"),
                    "previousFuturesClose": pick(raw, "Prvsclsgpric", "Previous Closing Price"),
                    "volume": pick(raw, "TtlTradgVol", "Total Traded Volume"),
                    "lotSize": pick(raw, "NewBrdLotQty", "Market Lot", "Lot Size"),
                })
    if not rows:
        diagnostics = {
            "csvHeaders": list(raw.keys()) if "raw" in locals() else [],
            "instrumentTypeCounts": instrument_counts,
            "requiredFieldRejections": rejection_counts,
            "sampleRejectedRows": sample_values,
        }
        raise ValueError(
            f"NSE archive {stamp} contained no valid index/stock futures rows; "
            f"diagnostics={json.dumps(diagnostics, separators=(',', ':'))}"
        )
    if options_output is not None:
        # Reuse the same downloaded ZIP; never issue a second NSE request.
        # Raw stock options stay outside public/ and are not committed.
        try:
            if {r["tradeDate"] for r in rows}!={day.isoformat()}:
                raise ValueError("Futures date mismatch")
            try:
                from .import_positional_archives import parse_options
            except ImportError:
                from import_positional_archives import parse_options
            with zipfile.ZipFile(io.BytesIO(payload)) as archive:
                option_rows=parse_options(archive.read(csv_names[0]),day.isoformat(),stock_only=True)
            result=dict(marketDate=day.isoformat(),sourceUrl=url,sourceSha256=hashlib.sha256(payload).hexdigest(),
                observedAt=dt.datetime.now(dt.timezone.utc).isoformat(),status="FETCHED",rows=option_rows)
        except (ValueError,KeyError,TypeError,zipfile.BadZipFile) as exc:
            result=dict(marketDate=day.isoformat(),sourceUrl=url,status="UNAVAILABLE",error_type=type(exc).__name__,rows=[])
        options_output.parent.mkdir(parents=True,exist_ok=True)
        tmp=options_output.with_suffix(".tmp")
        tmp.write_text(json.dumps(result,separators=(",",":"),allow_nan=False),encoding="utf-8")
        tmp.replace(options_output)
        print("Stock option capture:",result["status"],"|",len(result["rows"]),"rows")
    return filename, rows


def publish_dataset(filename, rows):
    dates = sorted({row["tradeDate"] for row in rows})
    if len(dates) != 1:
        raise ValueError(f"Archive contains unexpected trade dates: {dates[:5]}")
    market_date = dates[0]
    retrieved_at = dt.datetime.now(dt.timezone.utc).isoformat()
    payload = {
        "source": "NSE F&O UDiFF Common Bhavcopy Final",
        "sourceUrl": f"{BASE}/{filename}",
        "fileName": filename,
        "marketDate": market_date,
        "retrievedAt": retrieved_at,
        "rowCount": len(rows),
        "rows": rows,
    }
    serialized = json.dumps(payload, separators=(",", ":"))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    OUT.write_text(serialized, encoding="utf-8")
    history_file = HISTORY_DIR / f"{market_date}.json"
    history_file.write_text(serialized, encoding="utf-8")

    dates_available = sorted(
        path.stem for path in HISTORY_DIR.glob("????-??-??.json")
        if len(path.stem) == 10
    )
    index = {
        "source": "NSE F&O UDiFF Common Bhavcopy Final",
        "updatedAt": retrieved_at,
        "count": len(dates_available),
        "dates": [
            {"marketDate": date, "path": f"{date}.json"}
            for date in reversed(dates_available)
        ],
    }
    HISTORY_INDEX.write_text(json.dumps(index, separators=(",", ":")), encoding="utf-8")
    print(f"Published latest + history: {market_date} | {len(rows)} futures rows | {len(dates_available)} archived sessions")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--options-output",type=Path,default=None)
    args=parser.parse_args()
    if args.options_output and "public" in args.options_output.resolve().parts:
        parser.error("Raw option capture must stay outside public/")
    today = dt.datetime.now(dt.timezone.utc).date()
    errors = []
    for offset in range(0, 8):
        day = today - dt.timedelta(days=offset)
        try:
            filename, rows = fetch_for_date(day, args.options_output)
            publish_dataset(filename, rows)
            return
        except urllib.error.HTTPError as exc:
            errors.append(f"{day.isoformat()}: {exc}")
            if exc.code in (401,403,429):break
            time.sleep(2)
        except (urllib.error.URLError, TimeoutError, ValueError, zipfile.BadZipFile) as exc:
            errors.append(f"{day.isoformat()}: {exc}")
            time.sleep(2)
    print("Unable to fetch a valid NSE F&O UDiFF bhavcopy:\n" + "\n".join(errors), file=sys.stderr)
    raise SystemExit(1)


if __name__ == "__main__":
    main()
