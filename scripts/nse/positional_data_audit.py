"""Audit EOD archive quality without modifying source prices.

Large price discontinuities are candidates for reconciliation, not proof of a
corporate action. Never infer split ratios from prices alone.
"""
from collections import Counter,defaultdict
from math import isfinite

def valid(x):
    return isinstance(x,(int,float)) and not isinstance(x,bool) and isfinite(x) and x>0

def audit(days,cash,futures,options):
    if not len(days)==len(cash)==len(futures)==len(options):
        raise ValueError("Archive alignment mismatch")
    jumps=[];counts=Counter();symbols=Counter();ohlc_sessions=0
    for i,day in enumerate(days):
        eligible=set(futures[i])
        counts["futures_stock_days"]+=len(eligible)
        has_ohlc=False
        for s in eligible:
            row=cash[i].get(s)
            if not row:
                counts["missing_cash_stock_days"]+=1
                continue
            counts["matched_cash_stock_days"]+=1
            o,h,l,c=(row.get(k) for k in ("open","high","low","close"))
            if all(valid(x) for x in (o,h,l,c)) and l<=min(o,c)<=max(o,c)<=h:
                counts["matched_ohlc_stock_days"]+=1
                has_ohlc=True
            else:counts["missing_ohlc_stock_days"]+=1
            if i:
                old=cash[i-1].get(s,{}).get("close")
                if valid(old) and valid(c):
                    ret=100*(c/old-1)
                    if abs(ret)>=25:
                        symbols[s]+=1
                        jumps.append(dict(symbol=s,previous_date=days[i-1],date=day,
                            previous_close=old,close=c,change_pct=ret,status="UNRECONCILED_DISCONTINUITY"))
        ohlc_sessions+=has_ohlc
        counts["usable_options_stock_days"]+=len(eligible&set(options[i] or {}))
    return dict(counts=dict(counts),sessions=len(days),sessions_with_any_matched_ohlc=ohlc_sessions,
        options_sessions=sum(bool(x) for x in options),unreconciled_jump_count=len(jumps),
        affected_symbols=len(symbols),events=jumps,
        limitations="Raw closes; threshold misses smaller corporate actions and may flag genuine market moves. No price adjustment or deletion inferred.")

def sensitivity(rows):
    """Post-outcome diagnostic only; not an alternate selection or performance estimate."""
    clean=[r for r in rows if not r.get("large_jump")]
    flagged=[r for r in rows if r.get("large_jump")]
    def stats(a):
        return dict(n=len(a),mean_net15=sum(r["r15"] for r in a)/len(a) if a else None,
                    mean_exit_net=sum(r["exit_net"] for r in a)/len(a) if a else None)
    return dict(all_raw=stats(rows),flagged=stats(flagged),unflagged=stats(clean),
        status="UNRECONCILED" if flagged else "NO_LARGE_JUMP_FLAG",
        limitations="Post-outcome split is descriptive and selection-biased. Do not use unflagged subset as strategy certification.")
