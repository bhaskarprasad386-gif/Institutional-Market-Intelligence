"""Compare RSI/RS configurations on one explicitly supplied EOD CSV.

Research-only. Each configuration uses the same input and cost assumptions.
No annualized return or portfolio drawdown is inferred from trade averages.
"""
import json
from pathlib import Path
from backtest_pipeline import run_csv

CONFIGS = (
    ("RSI30_RS20",30,(20,)),
    ("RSI30_RS60",30,(60,)),
    ("RSI30_RS20_RS60",30,(20,60)),
    ("RSI35_RS20",35,(20,)),
    ("RSI35_RS60",35,(60,)),
    ("RSI35_RS20_RS60",35,(20,60)),
)

def compare(path: str | Path, *, adjustment_source: str, benchmark_source: str,
            cost_pct: float = 0.5, stop_pct: float = 8,
            target_pct: float = 20, min_sessions: int = 75) -> dict:
    if cost_pct < 0 or stop_pct <= 0 or target_pct <= 0:
        raise ValueError("Invalid trading assumptions")
    results = {}
    for name,rsi,rs in CONFIGS:
        report = run_csv(path,adjustment_source=adjustment_source,
                         benchmark_source=benchmark_source,rsi_threshold=rsi,
                         rs_windows=rs,cost_pct=cost_pct,stop_pct=stop_pct,
                         target_pct=target_pct,min_sessions=min_sessions)
        results[name] = {
            "eligible":report["eligible"],
            "signals":report.get("signals",0),
            "closed":report.get("closed",0),
            "open_censored":report.get("open_censored",0),
            "win_rate_pct":report.get("win_rate_pct"),
            "average_net_return_pct":report.get("average_net_return_pct"),
            "target_hit_rate_pct":report.get("target_hit_rate_pct"),
            "sample_warning":report.get("sample_warning",True),
            "quality_errors":report.get("quality_errors",[]),
        }
    ranked = sorted((name for name,v in results.items() if v["eligible"] and
                     v["closed"] >= 30 and v["average_net_return_pct"] is not None),
                    key=lambda name:(results[name]["average_net_return_pct"],
                                     results[name]["win_rate_pct"]),reverse=True)
    return {
        "configurations":results,
        "ranking_eligible":ranked,
        "winner":None, # no in-sample winner selection; walk-forward required
        "caution":"Ranking is descriptive, not an out-of-sample recommendation.",
        "cost_pct":cost_pct,"stop_pct":stop_pct,"target_pct":target_pct,
    }

def main():
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("csv")
    parser.add_argument("--adjustment-source",required=True)
    parser.add_argument("--benchmark-source",required=True)
    parser.add_argument("--output",default="")
    args=parser.parse_args()
    result=compare(args.csv,adjustment_source=args.adjustment_source,
                   benchmark_source=args.benchmark_source)
    data=json.dumps(result,indent=2,allow_nan=False)+"\n"
    if args.output:
        Path(args.output).write_text(data,encoding="utf-8")
    else:
        print(data)

if __name__=="__main__":
    main()
