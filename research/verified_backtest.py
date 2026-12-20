"""Fail-closed entry point for audited single-stock RSI research.

Unlike the legacy CSV adapter, this entry point REQUIRES a manifest whose
file hashes, source declarations, symbol and corporate-action review match.
Manifest review is an assertion, not independent verification by this code.
"""
import json
from pathlib import Path
from provenance_manifest import verify_manifest
from historical_join import join_archive
from rsi_signal_research import Daily, research_signals

def run_verified(archive_dir, stock_csv, benchmark_csv, manifest_path, *,
                 symbol, min_sessions=75, rsi_threshold=35,
                 rs_windows=(20,60), stop_pct=8, target_pct=20,
                 cost_pct=0.5):
    provenance=verify_manifest(manifest_path,stock_csv,benchmark_csv,symbol=symbol)
    if not provenance["eligible"]:
        return {"eligible":False,"stage":"PROVENANCE","errors":provenance["errors"],"trades":[]}
    manifest=json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    aligned=join_archive(
        archive_dir,stock_csv,benchmark_csv,symbol=symbol,
        adjustment_source=manifest["stock"]["source_url"],
        benchmark_source=manifest["benchmark"]["source_url"],
        min_sessions=min_sessions,require_complete_coverage=True)
    if not aligned["eligible"]:
        return {"eligible":False,"stage":"DATA_QUALITY",
                "errors":aligned["quality_errors"],"trades":[]}
    rows=[Daily(r["date"],float(r["open"]),float(r["high"]),float(r["low"]),
                float(r["close"]),float(r["benchmark_close"])) for r in aligned["rows"]]
    trades=research_signals(rows,rsi_threshold=rsi_threshold,
                            rs_windows=tuple(rs_windows),stop_pct=stop_pct,
                            target_pct=target_pct,cost_pct=cost_pct)
    closed=[t for t in trades if t["net_pct"] is not None]
    wins=sum(t["net_pct"]>0 for t in closed)
    return {"eligible":True,"stage":"COMPLETE","symbol":symbol,
            "sessions":len(rows),"signals":len(trades),"closed":len(closed),
            "open_censored":len(trades)-len(closed),
            "win_rate_pct":round(100*wins/len(closed),2) if closed else None,
            "sample_warning":len(closed)<30,"trades":trades,
            "limitations":["Manifest review is not independent corporate-action verification",
                           "Historical constituents and delisted stocks not yet reconstructed",
                           "Single-stock trade statistics are not portfolio returns"]}

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("--archive",required=True)
    p.add_argument("--stock-csv",required=True)
    p.add_argument("--benchmark-csv",required=True)
    p.add_argument("--manifest",required=True)
    p.add_argument("--symbol",required=True)
    args=p.parse_args()
    print(json.dumps(run_verified(args.archive,args.stock_csv,args.benchmark_csv,
                                  args.manifest,symbol=args.symbol),indent=2))
