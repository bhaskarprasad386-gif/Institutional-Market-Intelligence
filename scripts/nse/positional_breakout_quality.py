"""Independent false-breakout evidence gates for existing accumulation signals.
Fixed exploratory hypotheses. EOD OHLC geometry is not intraday order flow.
Missing inputs never count as positive confirmations.
"""
from math import isfinite
from statistics import median
from collections import Counter
try:
    from .positional_execution import bar_valid
except ImportError:
    from positional_execution import bar_valid

def number(x):
    return isinstance(x,(int,float)) and not isinstance(x,bool) and isfinite(x)
def positive(x):return number(x) and x>0

GATES=("CANDLE_ACCEPTANCE","PARTICIPATION_PERSISTENCE","ROLLOVER_COST_ALIGNMENT")
def candle_acceptance(rows,g):
    if len(rows)!=26 or not all(bar_valid(r) for r in rows[-6:]):
        return "MISSING_OHLC"
    if not positive(g.get("pivot")):return "MISSING_PIVOT"
    p=g["pivot"];bar=rows[-1];o,h,l,c=(bar[k] for k in ("open","high","low","close"))
    if h<=l:return "ZERO_RANGE"
    if (h-c)/(h-l)>.35 or (c-l)/(h-l)<.65:return "UPPER_WICK_REJECTION"
    if c<=o:return "NEGATIVE_CANDLE_BODY"
    if g.get("state")=="TRIGGER":
        # A close pivot is not the full prior high resistance.
        resistance=max(r["high"] for r in rows[-6:-1])
        if c<=resistance:return "PRIOR_HIGH_NOT_CLEARED"
        if 100*(c/resistance-1)>1.5:return "EXTENDED_ABOVE_RESISTANCE"
    elif g.get("state")=="PRE":
        resistance=max(r["high"] for r in rows[-6:-1])
        if not -1<=100*(c/resistance-1)<0:return "NOT_NEAR_PRIOR_HIGH"
    else:return "UNKNOWN_SETUP"
    return "PASS"

def participation_persistence(rows,fo_rows,f):
    if len(rows)!=26 or len(fo_rows)!=6 or any(not r for r in rows):return "MISSING_HISTORY"
    if any(not all(positive(r.get(k)) for k in ("close","volume","delivery")) or r["delivery"]>r["volume"] for r in rows):
        return "INVALID_CASH"
    baseline=rows[1:21]
    base_delivery=median(r["delivery"]*r["close"] for r in baseline)
    base_share=median(r["delivery"]/r["volume"] for r in baseline)
    last=rows[-5:]
    strong=sum(r["delivery"]*r["close"]>=1.2*base_delivery and
        r["delivery"]/r["volume"]>=base_share+.03 for r in last)
    if strong<3:return "DELIVERY_NOT_PERSISTENT"
    if last[-1]["delivery"]*last[-1]["close"]<median(r["delivery"]*r["close"] for r in last[:-1]):
        return "DELIVERY_FADING"
    keys=f.get("common_expiries")
    if not keys or len(set(keys))<2:return "MISSING_COMMON_OI"
    totals=[]
    for r in fo_rows:
        vals=[(r or {}).get("contract_oi",{}).get(k,{}).get("oi") for k in keys]
        if not all(number(v) and v>=0 for v in vals) or sum(vals)<=0:return "MISSING_COMMON_OI"
        totals.append(sum(vals))
    if totals[-1]<=max(totals[-3:-1]):return "OI_FADING"
    if sum(b>a for a,b in zip(totals[-4:-1],totals[-3:]))<2:return "OI_NOT_PERSISTENT"
    return "PASS"

def rollover_cost_alignment(history):
    if len(history)!=3 or any(not r for r in history):return "MISSING_ROLLOVER"
    if any(not r.get("expiry") or not r.get("bucket") for r in history):return "MISSING_ROLLOVER_IDENTITY"
    if len({(r["expiry"],r["bucket"]) for r in history})!=1:return "ROLLOVER_REGIME_CHANGED"
    if any(not all(number(r.get(k)) for k in ("roll_percentile","cost_percentile","cost")) for r in history):
        return "INVALID_ROLLOVER"
    if any(not 0<=r[k]<=100 for r in history for k in ("roll_percentile","cost_percentile")):return "INVALID_ROLLOVER"
    a,b=history[0],history[-1]
    if b["roll_percentile"]>=a["roll_percentile"]+5 and b["cost_percentile"]<=a["cost_percentile"]-5:
        return "ROLLOVER_COST_DIVERGENCE"
    if any(r["cost"]<=0 for r in history):return "NONPOSITIVE_ROLLOVER_COST"
    if b["roll_percentile"]<75 or b["cost_percentile"]<75:return "WEAK_ROLLOVER_CONTEXT"
    if b["roll_percentile"]<a["roll_percentile"] or b["cost_percentile"]<a["cost_percentile"]:
        return "ROLLOVER_OR_COST_FADING"
    return "PASS"

def compare(rows,summarize):
    """Matched baseline cohort, independently report pass, missing and rejection.
    No additional overlap filtering or comparison of dissimilar signal cohorts.
    """
    result={}
    for gate in (*GATES,"ALL_GATES"):
        statuses=Counter();groups={"PASS":[],"REJECTED":[],"MISSING":[]}
        missing_paths=Counter()
        for row in rows:
            states=row["gates"]
            status=states[gate] if gate!="ALL_GATES" else (
                "PASS" if all(states[k]=="PASS" for k in GATES) else
                "MISSING_INPUT" if any(states[k].startswith(("MISSING","INVALID")) for k in GATES) else "REJECTED")
            statuses[status]+=1
            group="PASS" if status=="PASS" else "MISSING" if status.startswith(("MISSING","INVALID")) else "REJECTED"
            if row["outcome"] is None:missing_paths[group]+=1
            else:groups[group].append(row["outcome"])
        result[gate]=dict(status_counts=dict(statuses),missing_paths=dict(missing_paths),
            groups={k:summarize(v) for k,v in groups.items()})
    return result
