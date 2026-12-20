"""Multi-stock six-month RSI/RS comparison with strict eligibility.

All input series must already be adjusted, independently reviewed, and
aligned to benchmark. No ranking is claimed to be out-of-sample.
"""
from collections import defaultdict
from math import isfinite
from annual_nse_six_month import run_six_month_targets
from rsi_signal_research import Daily

CONFIGS=tuple((rsi,windows) for rsi in (30,35) for windows in
              ((5,),(20,),(60,),(5,20),(5,60),(20,60),(5,20,60)))

def compare_portfolio(series,*,targets=(10,20,30),stop_pct=8,cost_pct=0.5,
                      min_sessions=75,min_closed=30):
    if min_sessions<75 or min_closed<1:
        raise ValueError("Insufficient research sample requirement")
    results={};exclusions={};all_trades=defaultdict(list)
    for symbol,source in sorted(series.items()):
        if not symbol or not isinstance(source,dict) or source.get("reviewed") is not True:
            exclusions[symbol]="UNREVIEWED_SOURCE";continue
        if source.get("adjusted") is not True or source.get("benchmark_aligned") is not True:
            exclusions[symbol]="UNADJUSTED_OR_UNALIGNED";continue
        rows=source.get("rows",[])
        if len(rows)<min_sessions:
            exclusions[symbol]="INSUFFICIENT_SESSIONS";continue
        if not all(isinstance(x,Daily) for x in rows):
            exclusions[symbol]="INVALID_DAILY_ROWS";continue
        for rsi,windows in CONFIGS:
            name=f"RSI{rsi}_RS"+("_".join(map(str,windows)))
            batch=run_six_month_targets(rows,rsi_threshold=rsi,rs_windows=windows,
                                        targets=targets,stop_pct=stop_pct,cost_pct=cost_pct)
            for target,trades in batch["trades"].items():
                for trade in trades:
                    all_trades[(name,target)].append({"symbol":symbol,**trade})
        results[symbol]={"sessions":len(rows),"first_date":rows[0].date,
                         "last_date":rows[-1].date}
    comparisons=[]
    for (name,target),trades in sorted(all_trades.items()):
        closed=[x for x in trades if x["net_pct"] is not None]
        target_hits=sum(x["status"] in ("TARGET","TARGET_GAP") for x in closed)
        net_positive=sum(x["net_pct"]>0 for x in closed)
        target_net=sum(x["net_pct"]>=float(target) for x in closed)
        comparisons.append({"strategy":name,"target_pct":float(target),
                            "stocks":len({x["symbol"] for x in trades}),
                            "signals":len(trades),"closed":len(closed),
                            "censored":len(trades)-len(closed),
                            "gross_target_hits":target_hits,
                            "net_positive_trades":net_positive,
                            "net_target_achieved":target_net,
                            "gross_target_hit_rate_closed_pct":round(100*target_hits/len(closed),2)
                            if closed else None,
                            "net_positive_rate_closed_pct":round(100*net_positive/len(closed),2)
                            if closed else None,
                            "mean_net_return_pct":round(sum(x["net_pct"] for x in closed)/len(closed),3)
                            if closed else None,
                            "sample_warning":len(closed)<min_closed})
    return {"eligible_stock_count":len(results),"excluded":exclusions,
            "comparisons":comparisons,"stock_coverage":results,
            "winner":None,"out_of_sample_verified":False,
            "limitations":["Eligibility flags are asserted by caller, not independently certified",
                           "No position sizing, portfolio capital, or overlap constraints",
                           "Closed-trade rates exclude censored trades",
                           "No survivorship-bias-corrected historical universe"]}
