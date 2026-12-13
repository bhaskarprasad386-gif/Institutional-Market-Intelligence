"""Exploratory inter-sector lead/lag evaluation on disjoint observation blocks.
Select relationships in development only; report later periods without retuning.
No index instrument, causal interpretation, or calibrated forecast.
"""
from collections import defaultdict
from statistics import mean

def evaluate(records,min_events=8):
    """Records contain same-date sector features and matured forward outcomes.
    Input must already be purged at split boundaries. Sample at least 17
    exchange sessions apart so 15-session outcome paths do not overlap."""
    groups=defaultdict(list)
    for r in sorted(records,key=lambda x:x["session"]):
        groups[r["session"]].append(r)
    samples=defaultdict(list)
    last=-100
    for session,rows in sorted(groups.items()):
        if session-last<17: continue
        last=session
        for a in rows:
            for b in rows:
                if a["sector"]==b["sector"]: continue
                trigger=a["relative5"]>0 and a["acceleration"]>=.75
                samples[(a["sector"],b["sector"])].append((trigger,b["relative10"],b["relative15"]))
    out={}
    for pair,rows in samples.items():
        yes=[r for r in rows if r[0]]
        no=[r for r in rows if not r[0]]
        if len(yes)<min_events or len(no)<min_events: continue
        out[pair]=dict(trigger_n=len(yes),control_n=len(no),
            effect10_pp=mean(r[1] for r in yes)-mean(r[1] for r in no),
            effect15_pp=mean(r[2] for r in yes)-mean(r[2] for r in no),
            trigger_outperform15_pct=100*mean(r[2]>0 for r in yes))
    return out

def report(splits,min_events=8):
    dev=evaluate(splits.get("development",[]),min_events)
    val=evaluate(splits.get("validation",[]),min_events)
    test=evaluate(splits.get("holdout",[]),min_events)
    candidates=[(key,x) for key,x in dev.items() if x["effect10_pp"]>0 and x["effect15_pp"]>0]
    candidates.sort(key=lambda x:(-x[1]["effect15_pp"],x[0]))
    return dict(status="EXPLORATORY" if dev else "INSUFFICIENT_HISTORY",
        development_pairs=len(dev),min_events_per_group=min_events,
        relationships=[dict(leader=key[0],follower=key[1],development=x,
                            validation=val.get(key),holdout=test.get(key))
                       for key,x in candidates[:10]],
        production_certified=False,
        limitations="Development ranking only; no multiple-testing correction or causal claim. Previously inspected archive is not fresh independent validation. Trigger/control differ in market context. Null later-period stats mean insufficient observations.")
