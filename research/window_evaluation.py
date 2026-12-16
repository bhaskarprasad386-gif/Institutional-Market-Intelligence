"""As-of 6/12-month RSI research without future-bar leakage.

Warm-up is included before each evaluation window. Positions are simulated
only through the as-of date, and trades are attributed by SIGNAL date.
This is single-symbol descriptive research, not a portfolio return.
"""
import json
from datetime import date
from pathlib import Path
from provenance_manifest import verify_manifest
from historical_join import join_archive
from rsi_signal_research import Daily, research_signals
from strategy_batch import CONFIGS

def _months_before(day, months):
    year=day.year
    month=day.month-months
    while month<=0:
        year-=1;month+=12
    from calendar import monthrange
    return date(year,month,min(day.day,monthrange(year,month)[1]))

def evaluate_windows(archive_dir,stock_csv,benchmark_csv,manifest_path,*,symbol,
                     as_of=None,months=(6,12),min_warmup=75,
                     cost_pct=0.5,stop_pct=8,target_pct=20):
    if cost_pct<0 or stop_pct<=0 or target_pct<=0 or min_warmup<60:
        raise ValueError("Invalid assumptions or warmup")
    if not months or any(not isinstance(m,int) or m<=0 for m in months):
        raise ValueError("Months must be positive integers")
    verified=verify_manifest(manifest_path,stock_csv,benchmark_csv,symbol=symbol)
    if not verified["eligible"]:
        return {"eligible":False,"stage":"PROVENANCE","errors":verified["errors"],"windows":{}}
    manifest=json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    joined=join_archive(archive_dir,stock_csv,benchmark_csv,symbol=symbol,
                        adjustment_source=manifest["stock"]["source_url"],
                        benchmark_source=manifest["benchmark"]["source_url"],
                        min_sessions=min_warmup,require_complete_coverage=True)
    if not joined["eligible"]:
        return {"eligible":False,"stage":"DATA_QUALITY",
                "errors":joined["quality_errors"],"windows":{}}
    rows=[Daily(r["date"],float(r["open"]),float(r["high"]),float(r["low"]),
                float(r["close"]),float(r["benchmark_close"])) for r in joined["rows"]]
    cutoff=date.fromisoformat(as_of) if as_of else date.fromisoformat(rows[-1].date)
    if cutoff>date.fromisoformat(rows[-1].date):
        raise ValueError("As-of date exceeds available history")
    rows=[r for r in rows if date.fromisoformat(r.date)<=cutoff]
    if not rows:
        raise ValueError("No data as of cutoff")
    windows={}
    for months_back in months:
        start=_months_before(cutoff,months_back)
        warmup=sum(date.fromisoformat(r.date)<start for r in rows)
        if warmup<min_warmup:
            windows[str(months_back)]={"eligible":False,"reason":"INSUFFICIENT_PRE_WINDOW_WARMUP",
                                      "warmup_sessions":warmup}
            continue
        configs={}
        for name,rsi,rs in CONFIGS:
            signals=research_signals(rows,rsi_threshold=rsi,rs_windows=rs,
                                     stop_pct=stop_pct,target_pct=target_pct,
                                     cost_pct=cost_pct)
            window_trades=[t for t in signals if start<=date.fromisoformat(t["signal_date"])<=cutoff]
            closed=[t for t in window_trades if t["net_pct"] is not None]
            wins=sum(t["net_pct"]>0 for t in closed)
            configs[name]={"signals":len(window_trades),"closed":len(closed),
                           "open_censored":len(window_trades)-len(closed),
                           "win_rate_pct":round(100*wins/len(closed),2) if closed else None,
                           "average_net_return_pct":round(sum(t["net_pct"] for t in closed)/len(closed),3) if closed else None,
                           "sample_warning":len(closed)<30}
        windows[str(months_back)]={"eligible":True,"start":start.isoformat(),
                                  "as_of":cutoff.isoformat(),"warmup_sessions":warmup,
                                  "configurations":configs,"winner":None}
    return {"eligible":any(v["eligible"] for v in windows.values()),"symbol":symbol,
            "as_of":cutoff.isoformat(),"windows":windows,
            "limitations":["Window includes only trades signaled within its dates",
                           "Incomplete positions are censored, never counted as wins",
                           "No survivorship-bias or portfolio-return correction",
                           "Manifest assertions require independent corporate-action review"]}

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    for field in ("archive","stock-csv","benchmark-csv","manifest","symbol"):
        p.add_argument("--"+field,required=True)
    p.add_argument("--as-of",default=None)
    a=p.parse_args()
    print(json.dumps(evaluate_windows(a.archive,a.stock_csv,a.benchmark_csv,
                                      a.manifest,symbol=a.symbol,as_of=a.as_of),indent=2))
