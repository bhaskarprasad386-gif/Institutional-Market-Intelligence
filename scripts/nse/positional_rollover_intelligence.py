"""Expiry-cycle-aware rollover research, separate from fresh OI confirmation.

Reported OI is unsigned. Carry-forward is an inference, not a matched account
transfer. Historical percentiles use only preceding same-DTE-bucket records.
No trading orders or production certification.
"""
from collections import Counter,defaultdict,deque
from datetime import date
from math import isfinite
from statistics import mean
try:
    from .positional_oi_integrity import continuity
    from .positional_common_oi import common_contract_features
    from .positional_adjusted_comparison import outcome
    from .positional_accumulation import cash_features
    from .positional_corporate_actions import cash_participation_window
except ImportError:
    from positional_oi_integrity import continuity
    from positional_common_oi import common_contract_features
    from positional_adjusted_comparison import outcome
    from positional_accumulation import cash_features
    from positional_corporate_actions import cash_participation_window

ARMS=("CYCLE_HIGH_ROLLOVER_COST","CYCLE_ROLLOVER_MIGRATION","CYCLE_ROLLOVER_FRESH_OI","CYCLE_ROLLOVER_CASH_OI")
def finite(x):
    return isinstance(x,(int,float)) and not isinstance(x,bool) and isfinite(x)

def bucket(day,expiry):
    d=(date.fromisoformat(expiry)-date.fromisoformat(day)).days
    if d<0:return None
    return "0_5" if d<=5 else "6_12" if d<=12 else "13_20" if d<=20 else "21_PLUS"

def percentile(value,history):
    if not finite(value) or len(history)<20 or not all(finite(x) for x in history):return None
    return 100*(sum(x<value for x in history)+.5*sum(x==value for x in history))/len(history)

def transition(old,new):
    """Separate observable migration from total expansion; do not identify buyers."""
    if not old or not new:return "MISSING_PREVIOUS"
    status=continuity(old,new)
    if status!="SAME_EXPIRY_REPORTED_OI_CONTINUOUS":return status
    near=new.get("near_delta");deferred=new.get("deferred_delta");total=new.get("oi_pct")
    if not all(finite(x) for x in (near,deferred,total)):return "INVALID_POSITIONING"
    if near<0<deferred:
        if total>=.5:return "MIGRATION_WITH_NET_EXPANSION"
        if total<=-.5:return "MIGRATION_WITH_NET_CONTRACTION"
        return "MIGRATION_NET_FLAT"
    if total>=.5:return "NET_EXPANSION_NO_NEAR_TO_DEFERRED_MIGRATION"
    if total<=-.5:return "NET_CONTRACTION"
    return "NET_FLAT"

def run(days,cash,futures,actions,events,cost=.3):
    if not len(days)==len(cash)==len(futures) or days!=sorted(set(days)):
        raise ValueError("Misaligned rollover history")
    action_dates=defaultdict(set)
    for s,d in actions:action_dates[s].add(d)
    for e in events:action_dates[e["symbol"]].add(e["date"])
    # Store only dated prior observations, not a full-sample percentile.
    history=defaultdict(deque)
    n=len(days);b1=int(n*.6);b2=int(n*.8)
    results={k:{a:[] for a in ARMS} for k in ("development","validation","holdout")}
    counts={k:Counter() for k in results}
    censored={k:Counter() for k in results}
    blocked={k:{a:{} for a in ARMS} for k in results}
    for i,day in enumerate(days):
        label,end=("development",b1) if i<b1 else ("validation",b2) if i<b2 else ("holdout",n)
        for s,f in futures[i].items():
            if day in action_dates[s]:
                for k in ("0_5","6_12","13_20","21_PLUS"):history.pop((s,k),None)
                counts[label]["boundary_reset"]+=1
                continue
            k=bucket(day,f["expiry"])
            roll,spread=f.get("full_roll"),f.get("cost")
            if not k or not all(finite(x) for x in (roll,spread)) or not 0<=roll<=100:continue
            h=history[(s,k)]
            while h and i-h[0][0]>252:h.popleft()
            rp=percentile(roll,[r[1] for r in h]);cp=percentile(spread,[r[2] for r in h])
            h.append((i,roll,spread))
            if i==0 or i+16>=end:continue
            counts[label]["examined"]+=1
            state=transition(futures[i-1].get(s),f)
            counts[label]["transition_"+state]+=1
            if rp is None or cp is None:
                counts[label]["insufficient_cycle_history"]+=1
                continue
            counts[label]["cycle_percentile_available"]+=1
            if rp<75 or cp<75 or spread<=0:continue
            # Same-day observable inputs only. Keep anomalous prior 5-day windows out.
            if i<5 or any(days[i-5]<ex<=day for ex in action_dates[s]):continue
            if state not in ("MIGRATION_NET_FLAT","MIGRATION_WITH_NET_EXPANSION",
                             "MIGRATION_WITH_NET_CONTRACTION","NET_EXPANSION_NO_NEAR_TO_DEFERRED_MIGRATION",
                             "NET_CONTRACTION","NET_FLAT"):continue
            arms=[ARMS[0]]
            if state.startswith("MIGRATION_"):arms.append(ARMS[1])
            common,_=common_contract_features([d.get(s) for d in futures[i-5:i+1]])
            if common and common["oi_change5_pct"]>=2 and common["oi_positive_days"]>=3 and state=="NET_EXPANSION_NO_NEAR_TO_DEFERRED_MIGRATION":
                arms.append(ARMS[2])
                if i>=25:
                    window=[d.get(s) for d in cash[i-25:i+1]]
                    adjusted,_=cash_participation_window(s,days[i-25:i+1],window,actions)
                    x=cash_features(adjusted[:-1],adjusted[-1])
                    if x and 0<=x["ret5"]<=5 and x["delivery_value_ratio"]>=1.2 and x["delivery_share_change_pp"]>=3 and not x["failed_breakout"]:
                        arms.append(ARMS[3])
            for arm in arms:
                counts[label]["eligible_"+arm]+=1
                if blocked[label][arm].get(s,-1)>=i:continue
                blocked[label][arm][s]=i+16
                closes=[r.get(s,{}).get("close") for r in cash[i+1:i+17]]
                value=outcome(s,days[i+1:i+17],closes,actions,cost)
                if value is None:
                    censored[label][arm]+=1
                    continue
                results[label][arm].append(dict(value,symbol=s,signal_date=day))
    def summarize(rows):
        return dict(n=len(rows),signal_dates=len({r["signal_date"] for r in rows}),
            **{k:mean(r[k] for r in rows) if rows else None for k in ("net3","net10","net15","mae3","mae15")},
            early_favorable_first_pct=100*mean(r["favorable_first_within3"] for r in rows) if rows else None,
            unresolved_outcomes=sum(r["unresolved_jump"] for r in rows))
    return dict(status="EXPLORATORY_ROLLOVER_RESEARCH",production_certified=False,
        parameters=dict(prior_sessions=252,min_same_bucket_records=20,percentile_floor=75,cost_pct=cost),
        splits={label:dict(counts=dict(counts[label]),censored=dict(censored[label]),
            variants={arm:summarize(rows) for arm,rows in variants.items()}) for label,variants in results.items()},
        limitations="Same-DTE bucket, not exact expiry-cycle normalization. Unsigned reported OI, no verified account transfer or unit conversion. Next-close proxy, partial split/bonus adjustment. No historical sector, options or earnings confirmation assumed. Previously inspected data, no independent certification.")
