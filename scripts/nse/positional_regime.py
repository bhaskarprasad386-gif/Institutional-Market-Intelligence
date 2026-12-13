"""Point-in-time market breadth and accumulation feature ablation.

This is an exploratory close-price research model, not a calibrated signal.
Breadth is the eligible futures-stock universe, not an official NSE index.
No future observations or current constituent lists are used.
"""
from statistics import median
import math

VARIANTS = ("regime_breadth", "relative_strength", "oi_persistence",
            "compression_trigger", "adaptive_confluence")


def pct(a,b):
    return 100*(a/b-1) if a>0 and b>0 else None


def market_context(current_fo, current_cash, history):
    if len(history)<20:
        return None
    returns, above = {}, []
    for s in current_fo:
        now=current_cash.get(s)
        prev=[d.get(s) for d in history[-20:]]
        if now is None or any(r is None for r in prev):
            continue
        closes=[r["close"] for r in prev]
        p=now["close"]
        if min([p]+closes)<=0:
            continue
        # Extreme price discontinuities cannot be interpreted without
        # corporate action reconciliation; mark history unusable.
        if any(abs(pct(b,a))>=25 for a,b in zip(closes,closes[1:]+[p])):
            continue
        returns[s]=pct(p,closes[-5])
        above.append(p>median(closes))
    if len(returns)<30:
        return None
    breadth=sum(above)/len(above)
    med=median(returns.values())
    regime="BULLISH" if breadth>=.6 and med>0 else "BEARISH" if breadth<=.4 and med<0 else "MIXED"
    return dict(regime=regime,breadth=breadth,median_5d=med,returns=returns,coverage=len(returns))


def research_candidates(current, cash, fo_history, cash_history, base_symbols):
    """Ablate filters on the same prior-close candidate universe.

    base_symbols are the early-positioning variant, not future winners.
    Each independent filter is compared to that common baseline.
    """
    ctx=market_context(current,cash,cash_history)
    if ctx is None or len(fo_history)<2:
        return
    for s in sorted(base_symbols):
        if s not in ctx["returns"]:
            continue
        r=current[s]
        recent=[d.get(s) for d in fo_history[-2:]]+[r]
        history=[d.get(s) for d in cash_history[-20:]]
        if any(x is None for x in history):
            continue
        closes=[x["close"] for x in history]
        price=cash[s]["close"]
        regime_ok=ctx["regime"]!="BEARISH"
        rs_ok=ctx["returns"][s]-ctx["median_5d"]>=1
        oi_ok=(all(x is not None for x in recent)
               and len({x["expiry"] for x in recent})==1
               and all(x["oi_pct"]>0 and not (x["near_delta"]<0<x["deferred_delta"]) for x in recent))
        range5=pct(max(closes[-5:]),min(closes[-5:]))
        range20=pct(max(closes),min(closes))
        compression_ok=(range20>0 and range5<=.5*range20
                        and price>=max(closes[-5:]) and price<=1.02*max(closes[-5:]))
        for variant,ok in zip(VARIANTS,(regime_ok,rs_ok,oi_ok,compression_ok,
                                       regime_ok and rs_ok and oi_ok and compression_ok)):
            if ok:
                yield s,variant
