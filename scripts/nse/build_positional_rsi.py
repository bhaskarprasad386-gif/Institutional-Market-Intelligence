#!/usr/bin/env python3
"""Build a read-only EOD scanner snapshot from archived NSE inputs."""
import datetime as dt
import json
import math
from pathlib import Path
from positional_rsi import evaluate
from positional_review import validate_calendar, validate_stock
from fetch_positional_indices import load_indices, atomic
from backfill_positional_ohlc import overlay, ROOT as OHLC_ROOT
from positional_trade_ledger import register, track

DATA=Path("public/data")
REVIEW=Path("config/positional-rsi-reviewed.json")
OUT=DATA/"positional-rsi-latest.json"
LEDGER=DATA/"positional-rsi-ledger.json"

def read(p):
    return json.loads(p.read_text(encoding="utf-8"))

def eod_screen(matrix, asof, stocks):
    """Descriptive data only. Never feed provisional RSI into evaluate or register."""
    if not asof or matrix.get("marketDate") != asof:
        raise ValueError("EOD matrix and cash dates differ")
    symbols = {s["symbol"] for s in stocks}
    seen = set()
    rows = []
    for row in matrix["rows"]:
        symbol = row["symbol"]
        if symbol not in symbols:
            continue
        if symbol in seen:
            raise ValueError("duplicate EOD constituent")
        seen.add(symbol)
        if row.get("marketDate") != asof:
            continue
        def numeric(name):
            x = row.get(name)
            return x if type(x) in (int, float) and math.isfinite(x) else None
        close = numeric("close")
        if close is None or close <= 0:
            continue
        item = {"symbol": symbol, "close": close, "dailyChangePct": numeric("dailyChangePct")}
        for field in ("rsiDaily14", "rsiWeekly14", "deliveryPct"):
            value = numeric(field)
            item[field] = value if value is not None and 0 <= value <= 100 else None
        rows.append(item)
    if not rows:
        raise ValueError("no matching cash rows for EOD screen")
    return sorted(rows, key=lambda r: r["symbol"])


def main():
    cache=read(DATA/"nifty50-constituents.json")
    stocks=cache["stocks"]
    archive=DATA/"nse-cash-delivery"
    days=sorted(archive.glob("????-??-??.json"))
    asof=days[-1].stem if days else None
    snapshot={"schemaVersion":1,"generatedAt":dt.datetime.now(dt.timezone.utc).isoformat(),
              "marketDate":asof,"ordersEnabled":False,"mode":"RESEARCH_ONLY","activationAuthorized":False,"historicalParity":"NOT_CERTIFIED",
              "source":"NSE dated cash and futures archives; independently reviewed calendar, index and corporate-action inputs",
              "rows":[],"warnings":[]}
    coverage=DATA/"nse-index-eod"/"coverage.json"
    if coverage.exists():
        try:
            c=read(coverage)
            snapshot["warnings"].append(f"Index archive: {c.get('available',0)}/{c.get('expectedCashSessions',0)} sessions; {c.get('status','UNKNOWN')}")
        except (OSError,ValueError,TypeError):
            snapshot["warnings"].append("INDEX_COVERAGE_UNREADABLE")
    previous=read(LEDGER) if LEDGER.exists() else {"schemaVersion":1,"ordersEnabled":False,"entries":{}}
    # Preserve prior entries on blocked runs; hide stale metrics rather than relabeling them.
    ledger={**previous,"marketDate":asof,"status":"BLOCKED","tracked":[]}
    if not asof or not REVIEW.exists():
        snapshot["warnings"].append("WAITING_FOR_REVIEWED_INPUTS: verified calendar, index mapping and corporate actions required")
        snapshot["rows"]=[{"symbol":s["symbol"],"sector":s.get("sector"),"status":"BLOCKED","reasons":["REVIEW_MANIFEST_MISSING"],"strategies":[]} for s in stocks]
    else:
        try:
            manifest=read(REVIEW)
            sessions=validate_calendar(manifest,[p.stem for p in days],asof)
            indices=load_indices(sessions,asof)
            if not indices:
                snapshot["warnings"].append("INDEX_ARCHIVE_UNAVAILABLE")
            symbols={s["symbol"] for s in stocks}|{e["symbol"] for e in previous["entries"].values()}
            history={s:[] for s in symbols}
            for path in days:
                p=read(path)
                if p.get("marketDate")!=path.stem:
                    raise ValueError("Cash archive date mismatch")
                side=OHLC_ROOT/(path.stem+".json")
                if side.exists():
                    p={**p,"rows":overlay(p,read(side),path.stem)}
                for r in p["rows"]:
                    if r.get("series")=="EQ" and r.get("symbol") in history and r.get("tradeDate")==path.stem:
                        history[r["symbol"]].append(r)
            futures={}
            fo=DATA/"nse-fo-history"
            for item in read(fo/"index.json").get("dates",[]) if (fo/"index.json").exists() else []:
                d=item["marketDate"]
                if d not in sessions[-80:]:
                    continue
                p=read(fo/item["path"])
                if p.get("marketDate")==d:
                    futures[d]=p["rows"]
            latest_fo=DATA/"nse-fo-latest.json"
            if latest_fo.exists():
                p=read(latest_fo)
                futures[p["marketDate"]]=p["rows"]
            snapshot["rows"]=[evaluate(s,history[s["symbol"]],sessions,indices,validate_stock(manifest["stocks"].get(s["symbol"]),asof),asof,futures) for s in stocks]
            entries=register(previous,snapshot)
            tracked=[track(e,history.get(e["symbol"],[]),sessions,validate_stock(manifest["stocks"].get(e["symbol"]),asof),asof) for e in entries.values()]
            ledger={"schemaVersion":1,"ordersEnabled":False,"marketDate":asof,"status":"RESEARCH_ONLY","entries":entries,"tracked":tracked}
            snapshot["warnings"].append("Simulated next NSE open; not an actual trade fill. Historical parity not yet certified.")
        except (ValueError,KeyError,TypeError,OSError,IndexError) as exc:
            snapshot["warnings"].append("INPUT_VALIDATION_FAILED: "+str(exc))
            snapshot["rows"]=[{"symbol":s["symbol"],"sector":s.get("sector"),"status":"BLOCKED","reasons":["INPUT_VALIDATION_FAILED"],"strategies":[]} for s in stocks]
    matrix = DATA / "nifty50-eod-latest.json"
    if asof and matrix.exists():
        snapshot["eodScreen"] = eod_screen(read(matrix), asof, stocks)
    atomic(LEDGER,ledger)
    OUT.parent.mkdir(parents=True,exist_ok=True)
    temporary=OUT.with_suffix(".tmp")
    temporary.write_text(json.dumps(snapshot,allow_nan=False,separators=(",",":")),encoding="utf-8")
    temporary.replace(OUT)
    print("Positional RSI Pro:",asof,len(snapshot["rows"]),"rows;",sum(r["status"]=="SETUP" for r in snapshot["rows"]),"research setups")

if __name__=="__main__":
    main()
