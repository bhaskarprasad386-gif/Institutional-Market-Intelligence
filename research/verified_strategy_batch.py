"""Run all six RSI/RS variants only through verified historical data.

Ranking is descriptive; do not select a winning strategy without independent
out-of-sample evaluation and an unbiased historical stock universe.
"""
import json
from pathlib import Path
from strategy_batch import CONFIGS
from verified_backtest import run_verified

def compare_verified(archive_dir,stock_csv,benchmark_csv,manifest_path,*,symbol,
                     min_sessions=75,cost_pct=0.5,stop_pct=8,target_pct=20):
    if cost_pct<0 or stop_pct<=0 or target_pct<=0:
        raise ValueError("Invalid trading assumptions")
    results={}
    for name,rsi,rs in CONFIGS:
        result=run_verified(archive_dir,stock_csv,benchmark_csv,manifest_path,
                            symbol=symbol,min_sessions=min_sessions,
                            rsi_threshold=rsi,rs_windows=rs,cost_pct=cost_pct,
                            stop_pct=stop_pct,target_pct=target_pct)
        if not result["eligible"]:
            return {"eligible":False,"stage":result["stage"],"errors":result["errors"],
                    "configurations":{},"winner":None}
        closed=[t for t in result["trades"] if t["net_pct"] is not None]
        avg=(sum(t["net_pct"] for t in closed)/len(closed)) if closed else None
        results[name]={"signals":result["signals"],"closed":len(closed),
                       "open_censored":result["open_censored"],
                       "win_rate_pct":result["win_rate_pct"],
                       "average_net_return_pct":round(avg,3) if avg is not None else None,
                       "sample_warning":len(closed)<30}
    ranked=sorted((name for name,v in results.items() if v["closed"]>=30),
                  key=lambda name:(results[name]["average_net_return_pct"],
                                   results[name]["win_rate_pct"]),reverse=True)
    return {"eligible":True,"symbol":symbol,"configurations":results,
            "ranking_eligible":ranked,"winner":None,
            "limitations":["Ranking is in-sample descriptive only",
                           "No historical constituent or delisting correction",
                           "No verified multi-stock portfolio performance"]}

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    for name in ("archive","stock-csv","benchmark-csv","manifest","symbol"):
        p.add_argument("--"+name,required=True)
    a=p.parse_args()
    print(json.dumps(compare_verified(a.archive,a.stock_csv,a.benchmark_csv,
                                      a.manifest,symbol=a.symbol),indent=2))
