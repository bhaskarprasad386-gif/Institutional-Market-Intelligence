"""Build compact same-date sector derivative summary from transient stock options.
No raw contracts in public output; no index trading, no calibrated forecast.
"""
import argparse
import json
from pathlib import Path
from datetime import datetime,timezone
try:
    from .positional_backtest import cash_snapshot,futures_snapshot
    from .positional_options import snapshot
    from .positional_sector_derivatives import aggregate
except ImportError:
    from positional_backtest import cash_snapshot,futures_snapshot
    from positional_options import snapshot
    from positional_sector_derivatives import aggregate

def build(root,raw,sector):
    d=sector.get("market_date")
    base=dict(market_date=d,membership_mode=sector.get("membership_mode"),
              membership_timestamp=sector.get("membership_timestamp"),
              membership_key=sector.get("membership_key"),
              generated_at=datetime.now(timezone.utc).isoformat(),
              status="UNAVAILABLE",sectors={},stocks={},eligible_stock_options=0)
    if not d or not raw or raw.get("marketDate")!=d or raw.get("status")!="FETCHED":
        base["reason"]="NO_MATCHED_DATE_STOCK_OPTIONS"
        return base
    path=root/"nse-cash-delivery"/(d+".json")
    if not path.exists():
        base["reason"]="NO_MATCHED_DATE_CASH"
        return base
    cash_payload=json.loads(path.read_text())
    fo_payload=json.loads((root/"nse-fo-latest.json").read_text())
    if cash_payload["marketDate"]!=d or fo_payload["marketDate"]!=d:
        base["reason"]="DATE_MISMATCH"
        return base
    symbols={r["symbol"] for r in fo_payload["rows"] if r.get("instrumentType") in ("STF","FUTSTK")}
    cash=cash_snapshot(cash_payload["rows"],d,symbols)
    futures=futures_snapshot(fo_payload["rows"],d,{s:x["close"] for s,x in cash.items()})
    features=snapshot(raw["rows"],d,cash,futures)
    result=aggregate(sector["sectors"],features)
    cohort={s for x in sector["sectors"].values() for s in x["symbols"]}
    stocks={s:dict(expiry=x["expiry"],paired_strikes=x["paired_strikes"],lot_comparable=x["lot_comparable"],
                   iv_model=x.get("volatility_model",{}).get("model"),pcr_change=x["pcr_change"],oi_pcr=x["oi_pcr"],
                   put_oi_change_pct=x["put_oi_change_pct"],call_oi_change_pct=x["call_oi_change_pct"],
                   atm_iv_pct=x.get("volatility_model",{}).get("atm_iv_pct"),
                   wing_skew_vol_points=x.get("volatility_model",{}).get("wing_skew_vol_points"),
                   iv_term_slope_vol_points=x.get("iv_term_slope_vol_points"))
            for s,x in features.items() if s in cohort}
    base.update(status="RESEARCH_ONLY" if any(x["status"]=="PCR_COVERED" for x in result.values()) else "INSUFFICIENT_COVERAGE",
        eligible_stock_options=len(features),sectors=result,stocks=stocks,source_url=raw.get("sourceUrl"),
        source_sha256=raw.get("sourceSha256"),source_observed_at=raw.get("observedAt"),
        limitations="Equal-stock median; OI PCR is unsigned. IV is Black-76 EOD estimate. No inference of dealer positioning. Coverage gates apply.")
    return base

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=Path("public/data"))
    p.add_argument("--raw",type=Path,required=True)
    p.add_argument("--output",type=Path,default=Path("public/data/sector-options-latest.json"))
    a=p.parse_args()
    sector=json.loads((a.root/"sector-rotation-latest.json").read_text())
    raw=json.loads(a.raw.read_text()) if a.raw.exists() else None
    result=build(a.root,raw,sector)
    tmp=a.output.with_suffix(".tmp")
    tmp.write_text(json.dumps(result,allow_nan=False,separators=(",",":")),encoding="utf-8")
    tmp.replace(a.output)
    print(json.dumps({"status":result["status"],"market_date":result["market_date"],"eligible_stock_options":result["eligible_stock_options"],"sectors":len(result["sectors"])}))
