"""Strict CSV-to-RSI positional backtest adapter.

Expected CSV: date,open,high,low,close,benchmark_close. All stock OHLC
must be adjusted and benchmark aligned. No implicit data download or fills.
"""
import csv
import json
from pathlib import Path
from data_quality import validate_eod
from rsi_signal_research import Daily, research_signals

def run_csv(path: str | Path, *, adjustment_source: str, benchmark_source: str,
            rsi_threshold: int = 35, rs_windows: tuple[int, ...] = (20, 60),
            stop_pct: float = 8, target_pct: float = 20,
            cost_pct: float = 0.5, min_sessions: int = 75) -> dict:
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        required = {"date","open","high","low","close","benchmark_close"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("Missing aligned OHLC and benchmark columns")
        raw = list(reader)
    quality = validate_eod(raw,adjusted=True,adjustment_source=adjustment_source,
                           benchmark_source=benchmark_source,min_sessions=min_sessions)
    if not quality.eligible:
        return {"eligible":False,"quality_errors":list(quality.errors),
                "quality_warnings":list(quality.warnings),"trades":[]}
    rows = [Daily(r["date"],float(r["open"]),float(r["high"]),
                  float(r["low"]),float(r["close"]),float(r["benchmark_close"])) for r in raw]
    signals = research_signals(rows,rsi_threshold=rsi_threshold,rs_windows=rs_windows,
                               stop_pct=stop_pct,target_pct=target_pct,cost_pct=cost_pct)
    closed = [s for s in signals if s["net_pct"] is not None]
    returns = [s["net_pct"] for s in closed]
    return {
        "eligible":True,
        "method":"EOD_CLOSE_SIGNAL_NEXT_OPEN_ENTRY",
        "rsi_threshold":rsi_threshold,"rs_windows":list(rs_windows),
        "adjustment_source":adjustment_source,"benchmark_source":benchmark_source,
        "quality_warnings":list(quality.warnings),
        "signals":len(signals),"closed":len(closed),
        "open_censored":len(signals)-len(closed),
        "win_rate_pct":round(100*sum(v>0 for v in returns)/len(returns),2) if returns else None,
        "average_net_return_pct":round(sum(returns)/len(returns),3) if returns else None,
        "target_hit_rate_pct":round(100*sum(s["status"].startswith("TARGET") for s in closed)/len(closed),2) if closed else None,
        "sample_warning":len(closed)<30,
        "trades":signals,
        "limitations":["Single-symbol independent trades; no portfolio drawdown",
                       "Intraday stop/target collision assumes stop first",
                       "Adjustment provenance is declared, not independently verified",
                       "No survivorship-bias correction"],
    }

def main():
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("csv")
    parser.add_argument("--adjustment-source",required=True)
    parser.add_argument("--benchmark-source",required=True)
    parser.add_argument("--rsi",type=int,choices=[30,35],default=35)
    parser.add_argument("--rs",type=int,nargs="+",default=[20,60])
    parser.add_argument("--output",default="")
    args=parser.parse_args()
    report=run_csv(args.csv,adjustment_source=args.adjustment_source,
                   benchmark_source=args.benchmark_source,rsi_threshold=args.rsi,
                   rs_windows=tuple(args.rs))
    content=json.dumps(report,indent=2,allow_nan=False)
    if args.output:
        Path(args.output).write_text(content+"\n",encoding="utf-8")
    else:
        print(content)

if __name__=="__main__":
    main()
