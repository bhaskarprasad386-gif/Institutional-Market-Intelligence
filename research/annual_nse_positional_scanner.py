"""EOD positional scanner using backtest-approved RSI30/35 + RS5/20/60 rules.

Fail closed: no approved out-of-sample strategy evidence means no BUY.
No order placement, no broker connection, no auto-promotion of strategies.
"""
from datetime import date
from math import isfinite
from rsi_signal_research import Daily,rsi_wilder,relative_strength
from annual_nse_portfolio_compare import CONFIGS

def scan_eod(universe,approvals,*,as_of,min_sessions=75):
    date.fromisoformat(as_of)
    allowed={f"RSI{rsi}_RS"+("_".join(map(str,ws))):(rsi,ws) for rsi,ws in CONFIGS}
    signals=[];blocked={}
    if not isinstance(approvals,dict):raise ValueError("Approval registry required")
    for symbol,src in sorted(universe.items()):
        if not isinstance(src,dict) or src.get("reviewed") is not True or src.get("adjusted") is not True or src.get("benchmark_aligned") is not True:
            blocked[symbol]="DATA_NOT_VERIFIED";continue
        rows=src.get("rows",[])
        if len(rows)<min_sessions or not all(isinstance(r,Daily) for r in rows):
            blocked[symbol]="INSUFFICIENT_OR_INVALID_HISTORY";continue
        if rows[-1].date!=as_of or [r.date for r in rows]!=sorted(set(r.date for r in rows)):
            blocked[symbol]="STALE_OR_DUPLICATE_SESSIONS";continue
        if any(not all(isfinite(v) and v>0 for v in (r.open,r.high,r.low,r.close,r.benchmark_close))
               or not(r.low<=r.open<=r.high and r.low<=r.close<=r.high) for r in rows):
            blocked[symbol]="INVALID_OHLC";continue
        rsi=rsi_wilder([r.close for r in rows])[-1]
        if rsi is None:blocked[symbol]="RSI_NOT_READY";continue
        passed=[]
        for name,approval in approvals.items():
            if name not in allowed:continue
            if not isinstance(approval,dict) or approval.get("approved") is not True or approval.get("out_of_sample_verified") is not True:
                continue
            if approval.get("min_test_closed",0)<10 or approval.get("source_sha256") is None:
                continue
            threshold,windows=allowed[name]
            if rsi>threshold:continue
            values={w:relative_strength(rows,len(rows)-1,w) for w in windows}
            if all(v is not None and v>0 for v in values.values()):
                passed.append({"strategy":name,"rsi":round(rsi,3),
                               "relative_strength_pct":{str(w):round(v,3) for w,v in values.items()}})
        if passed:
            signals.append({"symbol":symbol,"date":as_of,"signal":"EOD_WATCH_FOR_NEXT_OPEN",
                            "matched_rules":passed,"orders_enabled":False})
        else:blocked[symbol]="NO_APPROVED_MATCHING_RULE"
    return {"as_of":as_of,"signals":signals,"blocked":blocked,"orders_enabled":False,
            "warning":"Research screening only; not a guaranteed return or executable order."}
