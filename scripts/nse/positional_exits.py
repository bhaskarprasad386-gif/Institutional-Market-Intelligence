"""Research-only exit policy comparison on close proxies.
Decisions at a close execute at the NEXT observed close, never the same close.
No assumed stop-price fill, intraday path, or guaranteed loss cap.
"""
from statistics import mean
from collections import Counter
import math

POLICIES=("fixed_10","fixed_15","early_failure_3","trailing_close","volatility_adaptive")


def exit_paths(closes, prior_closes, cost=.3):
    if len(closes)!=16 or any(x is None or x<=0 for x in closes):
        return {}
    entry=closes[0]
    returns=[100*(p/entry-1) for p in closes[1:]]
    result={}
    def add(name,day,reason):
        result[name]=dict(day=day,reason=reason,net=returns[day-1]-cost)
    add("fixed_10",10,"time")
    add("fixed_15",15,"time")
    for policy in POLICIES[2:]:
        if policy=="volatility_adaptive":
            if len(prior_closes)!=21 or any(x is None or x<=0 for x in prior_closes):
                continue
            r=[abs(100*(b/a-1)) for a,b in zip(prior_closes,prior_closes[1:])]
            if max(r)>=25:
                continue
            scale=min(4,max(1.5,2*sorted(r)[len(r)//2]))
        else:
            scale=2
        peak=0
        for day,ret in enumerate(returns[:-1],1):
            peak=max(peak,ret)
            reason=None
            if ret<=-scale:
                reason="stop_decision"
            elif ret>=2*scale:
                reason="target_decision"
            elif policy=="early_failure_3" and day==3 and ret<=0:
                reason="early_failure"
            elif policy in ("trailing_close","volatility_adaptive") and peak>=scale and peak-ret>=scale:
                reason="trailing_decision"
            if reason:
                add(policy,day+1,reason)
                break
        else:
            add(policy,15,"time")
    return result


def summarize_exits(rows):
    out={}
    for policy in POLICIES:
        trades=[r["exit_policies"][policy] for r in rows if policy in r.get("exit_policies",{})]
        net=[r["net"] for r in trades]
        out[policy]=dict(n=len(net),mean_net=mean(net) if net else None,
            win_pct=100*mean(v>0 for v in net) if net else None,
            worst=min(net) if net else None,
            mean_holding=mean(r["day"] for r in trades) if net else None,
            reasons=dict(Counter(r["reason"] for r in trades)))
    return out


def exposure_diagnostic(rows, max_slots=5):
    """Schedule capped equal-slot research signals; not a portfolio backtest.

    Selection is deterministic alphabetical within date, not future performance.
    Input contains complete paths only: missing-path selection bias remains.
    No capital compounding or mark-to-market drawdown is claimed.
    """
    active={}
    accepted=[]
    skips=0
    max_used=0
    for r in sorted(rows,key=lambda r:(r["signal_date"],r["symbol"])):
        day=r["signal_date"]
        active={s:end for s,end in active.items() if end>=day}
        if r["symbol"] in active or len(active)>=max_slots:
            skips+=1
            continue
        active[r["symbol"]]=r["last_date"]
        max_used=max(max_used,len(active))
        accepted.append(r)
    return dict(max_slots=max_slots,accepted=len(accepted),skipped=skips,max_used=max_used,
        mean_fixed15_net=mean(r["r15"] for r in accepted) if accepted else None,
        research_only=True,complete_paths_only=True)
