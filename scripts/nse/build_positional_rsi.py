#!/usr/bin/env python3
"""Build a read-only EOD scanner snapshot from archived NSE inputs."""
import datetime as dt
import json
from pathlib import Path
from positional_rsi import evaluate

DATA=Path("public/data")
REVIEW=Path("config/positional-rsi-reviewed.json")
OUT=DATA/"positional-rsi-latest.json"

def read(p):
    return json.loads(p.read_text(encoding="utf-8"))

def main():
    cache=read(DATA/"nifty50-constituents.json")
    stocks=cache["stocks"]
    archive=DATA/"nse-cash-delivery"
    days=sorted(archive.glob("????-??-??.json"))
    asof=days[-1].stem if days else None
    snapshot={"schemaVersion":1,"generatedAt":dt.datetime.now(dt.timezone.utc).isoformat(),
              "marketDate":asof,"ordersEnabled":False,"mode":"RESEARCH_ONLY",
              "source":"NSE dated cash and futures archives; independently reviewed calendar, index and corporate-action inputs",
              "rows":[],"warnings":[]}
    if not asof or not REVIEW.exists():
        snapshot["warnings"].append("WAITING_FOR_REVIEWED_INPUTS: verified calendar, index mapping and corporate actions required")
        snapshot["rows"]=[{"symbol":s["symbol"],"sector":s.get("sector"),"status":"BLOCKED","reasons":["REVIEW_MANIFEST_MISSING"],"strategies":[]} for s in stocks]
    else:
        try:
            manifest=read(REVIEW)
            sessions=manifest["sessions"]
            if sessions!=sorted(set(sessions)) or not manifest.get("calendarSource") or not manifest.get("calendarVerifiedThrough"):
                raise ValueError("Invalid reviewed trading calendar")
            week_end=(dt.date.fromisoformat(asof)+dt.timedelta(days=6-dt.date.fromisoformat(asof).weekday())).isoformat()
            if manifest["calendarVerifiedThrough"]<week_end:
                raise ValueError("Calendar does not cover full current week")
            if not manifest.get("indexSource") or not manifest.get("indexVerifiedThrough") or manifest["indexVerifiedThrough"]<asof:
                raise ValueError("Index source or date not verified")
            indices=manifest["indices"]
            history={s["symbol"]:[] for s in stocks}
            for path in days:
                p=read(path)
                if p.get("marketDate")!=path.stem:
                    raise ValueError("Cash archive date mismatch")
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
            snapshot["rows"]=[evaluate(s,history[s["symbol"]],sessions,indices,manifest["stocks"].get(s["symbol"]),asof,futures) for s in stocks]
            snapshot["warnings"].append("Research snapshot only; next-open fills and target tracking not yet recorded.")
        except (ValueError,KeyError,TypeError,OSError,IndexError) as exc:
            snapshot["warnings"].append("INPUT_VALIDATION_FAILED: "+str(exc))
            snapshot["rows"]=[{"symbol":s["symbol"],"sector":s.get("sector"),"status":"BLOCKED","reasons":["INPUT_VALIDATION_FAILED"],"strategies":[]} for s in stocks]
    OUT.parent.mkdir(parents=True,exist_ok=True)
    temporary=OUT.with_suffix(".tmp")
    temporary.write_text(json.dumps(snapshot,allow_nan=False,separators=(",",":")),encoding="utf-8")
    temporary.replace(OUT)
    print("Positional RSI Pro:",asof,len(snapshot["rows"]),"rows;",sum(r["status"]=="SETUP" for r in snapshot["rows"]),"research setups")

if __name__=="__main__":
    main()
